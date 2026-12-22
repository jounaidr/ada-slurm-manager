"""Builds the Slurm job script for slurmrestd."""


def build_script(script_body: str, sync_interval_seconds: int) -> str:
    lines = [
        "#!/bin/bash",
        "export RCLONE_CONFIG=/dev/null",
        "export RCLONE_WEBDAV_USER=$SLURM_JOB_ID",
        "JOB_PATH=$HOME/ada-$SLURM_JOB_ID",
        "mkdir -p $JOB_PATH",
        "exec > $JOB_PATH/stdout.log 2> $JOB_PATH/stderr.log",
        # Poll ada-slurm-manager for scratch and input initialization
        "until rclone lsf :webdav:$SLURM_JOB_ID/.ready > /dev/null 2>&1; do sleep 5; done",
        # Pull input files staged by ada-slurm-manager
        "rclone copy :webdav:$SLURM_JOB_ID/ $JOB_PATH/ --exclude '.webdav_token' --exclude '.ready' --exclude '.ceph_home'",
        # Stop file in /tmp so rclone never sees it
        "STOP_FILE=/tmp/.ada_sync_stop_$SLURM_JOB_ID",
        f'(while [ ! -f "$STOP_FILE" ] && sleep {sync_interval_seconds}; do',
        "rclone copy $JOB_PATH/ :webdav:$SLURM_JOB_ID/ --exclude '.nfs*' --size-only --max-size 1G",
        "done) &",
        "SYNC_PID=$!",
        script_body.strip(),
        # STOP_FILE signals loop to exit cleanly before final push
        "touch $STOP_FILE",
        "wait $SYNC_PID 2>/dev/null",
        "rm -f $STOP_FILE",
        "rclone copy $JOB_PATH/ :webdav:$SLURM_JOB_ID/ --exclude '.nfs*' --size-only",
        "rclone_exit=$?",
        # signal monitor to run final ceph sync and clean up scratch
        "echo $rclone_exit | rclone rcat :webdav:$SLURM_JOB_ID/.done",
        # close stdout.log/stderr.log before rm
        "exec > /dev/null 2>&1",
        "[ $rclone_exit -eq 0 ] && rm -rf $JOB_PATH",
    ]
    return "\n".join(lines)
