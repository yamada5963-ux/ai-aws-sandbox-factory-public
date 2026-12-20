import re
import subprocess

INSTANCE_ID_PATTERN = re.compile(r"^i-[0-9a-f]{8,17}$")

def container_name(instance_id):
    if not INSTANCE_ID_PATTERN.fullmatch(instance_id):
        raise ValueError("不正なEC2 Instance IDです。")
    return f"aws-ec2-{instance_id}"

def run_docker(args, timeout=60):
    result = subprocess.run(
        ["docker"] + args,
        capture_output=True,
        text=True,
        timeout=timeout
    )
    return result.returncode, result.stdout, result.stderr

def create_linux(instance_id):
    name = container_name(instance_id)

    return run_docker([
        "run", "-d",
        "--name", name,
        "--label", f"aws.ec2.instance_id={instance_id}",
        "--cpus", "1.0",
        "--memory", "1g",
        "--network", "none",
        "--security-opt", "no-new-privileges",
        "--cap-drop", "ALL",
        "ubuntu:24.04",
        "sleep", "infinity"
    ])

def start_linux(instance_id):
    return run_docker(["start", container_name(instance_id)])

def stop_linux(instance_id):
    return run_docker(["stop", container_name(instance_id)])

def delete_linux(instance_id):
    return run_docker(["rm", "-f", container_name(instance_id)])

def linux_info(instance_id):
    return run_docker([
        "exec", container_name(instance_id),
        "cat", "/etc/os-release"
    ])

def linux_system_info(instance_id, info_type):
    commands = {
        "kernel": ["uname", "-a"],
        "memory": ["cat", "/proc/meminfo"],
        "disk": ["df", "-h"],
        "files": ["ls", "-la", "/"]
    }

    if info_type not in commands:
        raise ValueError("未対応の情報種別です。")

    return run_docker([
        "exec",
        container_name(instance_id),
        *commands[info_type]
    ])

def linux_allowed_command(instance_id, command_type):
    commands = {
        "os": ["cat", "/etc/os-release"],
        "hostname": ["hostname"],
        "date": ["date"],
        "process": ["ps", "aux"],
        "pwd": ["pwd"],
        "tmp_files": ["ls", "-la", "/tmp"]
    }

    if command_type not in commands:
        raise ValueError("許可されていないコマンドです。")

    return run_docker([
        "exec",
        container_name(instance_id),
        *commands[command_type]
    ])


def linux_container_status(instance_id):
    """EC2 Instance IDに対応するUbuntuコンテナの状態を取得する。"""

    name = container_name(instance_id)

    code, out, err = run_docker([
        "container",
        "inspect",
        "--format",
        "{{.State.Status}}",
        name
    ])

    if code == 0:
        return out.strip()

    # コンテナが存在しない場合
    if "No such" in err:
        return "not_found"

    raise RuntimeError(
        f"Docker状態取得に失敗しました: {err or out}"
    )
