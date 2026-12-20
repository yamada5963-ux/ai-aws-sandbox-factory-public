from ec2_linux import (
    create_linux,
    start_linux,
    stop_linux,
    delete_linux,
    linux_info,
    linux_system_info,
    linux_allowed_command,
    linux_container_status
)
import json
import re
import subprocess
import tempfile
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
import os
import hmac
import time
import sqlite3
import fcntl
from contextlib import contextmanager

st.set_page_config(page_title="AI AWS Sandbox Factory", page_icon="🚀", layout="wide")

# ==========================================
# Docker操作は全Streamlitセッションで同時に1件だけ実行する。
@contextmanager
def docker_operation():
    with open("/tmp/ai-sandbox-docker-operation.lock", "a+") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


BASE_DIR = Path(__file__).resolve().parent
COMPOSE_FILES = {
    "PostgreSQL": BASE_DIR / "sandbox/postgresql/compose.yaml",
    "LocalStack": BASE_DIR / "sandbox/localstack/compose.yaml",
    "FastAPI": BASE_DIR / "sandbox/fastapi/compose.yaml",
}
LANGUAGES = ["Python", "Java", "Node.js"]
ENVIRONMENTS = list(COMPOSE_FILES)
LOCALSTACK_CONTAINER = "ai-sandbox-localstack"


def run_command(command, timeout=120, input_bytes=None):
    try:
        result = subprocess.run(
            command, input=input_bytes, capture_output=True,
            timeout=timeout, check=False,
        )
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return 1, "", "実行がタイムアウトしました。"
    except OSError as exc:
        return 1, "", f"コマンドを実行できません: {exc}"

def ensure_docker_network():

    network_name = "ai-sandbox-network"

    # ネットワークが存在するか確認
    code, out, err = run_command(
        ["docker", "network", "inspect", network_name]
    )

    if code == 0:
        return True, "Dockerネットワークは作成済みです。"

    # ネットワークが存在しなければ作成
    code, out, err = run_command(
        ["docker", "network", "create", network_name]
    )

    if code == 0:
        return True, "Dockerネットワークを作成しました。"

    return False, f"Dockerネットワークの作成に失敗しました: {err}"

def compose(environment, args):
    file = COMPOSE_FILES[environment]
    if not file.is_file():
        return 1, "", f"設定ファイルがありません: {file}"
    # PostgreSQL / FastAPIの構築時にネットワークを準備
    if environment in ("PostgreSQL", "FastAPI") and "up" in args:
        success, message = ensure_docker_network()
        if not success:
            return 1, "", message
    return run_command([
        "docker",
        "compose",
        "--env-file",
        str(BASE_DIR / ".env"),
        "-f",
        str(file),
        *args
    ])

def awslocal(args):
    return run_command(["docker", "exec", LOCALSTACK_CONTAINER, "awslocal", *args], timeout=60)


def parse_proposal(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"JSON形式が正しくありません: {exc.msg}"
    if not isinstance(data, dict):
        return None, "JSONの最上位はオブジェクトにしてください。"
    required = ("language", "framework", "database", "container")
    if any(not isinstance(data.get(k), str) for k in required):
        return None, "language、framework、database、containerには文字列を指定してください。"
    return {k: data[k].strip() for k in required}, None


def suggested_environment(data):
    if data["container"] != "Docker" or data["language"] != "Python":
        return None
    if data["framework"] == "FastAPI" and data["database"] == "PostgreSQL":
        return "FastAPI"
    if data["framework"] in ("", "なし", "未指定") and data["database"] == "PostgreSQL":
        return "PostgreSQL"
    if data["framework"] in ("", "なし", "未指定") and data["database"] == "S3":
        return "LocalStack"
    return None


def validate(data, selected):
    if not isinstance(data, dict):
        return False, "AI解析結果を取り込んでください。"
    expected = suggested_environment(data)
    if expected is None:
        return False, "提案に含まれる言語・フレームワーク・サービスの組み合わせは未対応です。"
    if selected != expected:
        return False, f"AI提案は{expected}向けですが、選択中は{selected}です。"
    return True, "構成チェックOK"


for key, default in (("language_select", "Python"), ("environment_select", "PostgreSQL"),
                     ("ai_result", None), ("last_result", None)):
    if key not in st.session_state:
        st.session_state[key] = default

st.title("☁️ AI AWS Sandbox Factory")
st.caption("LocalStackを使用したAWS S3・EC2検証環境")

# AWS専用構成
environment = "LocalStack"

st.subheader("① AWS環境管理")

st.info(
    "LocalStackでS3・EC2 APIを検証します。"
    "EC2に対応するLinux実行環境は今後追加します。"
)

if st.button("🚀 LocalStackを起動", type="primary"):
    with docker_operation() as acquired:
        if not acquired:
            st.warning("他のDocker操作が実行中です。")
            st.stop()

        with st.spinner("LocalStackを起動しています..."):
            code, out, err = compose("LocalStack", ["up", "-d"])

    if code == 0:
        st.success("LocalStackの起動処理が完了しました。")
    else:
        st.error(err or out)


left, right = st.columns(2)
with left:
    if st.button("📊 状態確認"):
        code, out, err = compose(environment, ["ps"])
        if code == 0:
            st.code(out or "稼働中のコンテナはありません。")
        else:
            st.error(err or "状態取得に失敗しました。")
with right:
    if st.button("⏹ Sandboxを停止"):
        with docker_operation() as acquired:
            if not acquired:
                st.warning("他の利用者がDocker操作中です。")
                st.stop()
            code, out, err = compose(environment, ["stop"])
        if code == 0:
            st.success(f"{environment}を停止しました。")
        else:
            st.error(err or "停止に失敗しました。")
if environment == "FastAPI":
    if st.button("🔎 /db-check を確認"):
        code, out, err = run_command(["curl", "-fsS", "--max-time", "10", "http://127.0.0.1:8000/db-check"], timeout=15)
        if code == 0:
            st.success("DB接続APIが応答しました。")
            st.code(out)
        else:
            st.error("DB接続APIの確認に失敗しました。PostgreSQLの稼働状態も確認してください。")
            st.code(err or out)

if environment == "LocalStack":
    st.subheader("② S3管理・ホームページプレビュー")

    # サンプルHTMLのダウンロード
    st.write("### 🌐 S3動作確認用サンプル")
    st.write(
        "サンプルのindex.htmlをダウンロードし、"
        "S3にアップロードして動作確認できます。"
    )
    sample_html = BASE_DIR / "index.html"
    if sample_html.is_file():
        st.download_button(
            label="📥 サンプルHTMLをダウンロード",
            data=sample_html.read_bytes(),
            file_name="index.html",
            mime="text/html",
            key="download_sample_html"
        )
    else:
        st.warning(
            "サンプルHTMLが見つかりません。"
        )

    if st.button("📂 バケット一覧を取得"):
        code, out, err = awslocal(["s3", "ls"])
        if code == 0:
            st.code(out or "バケットはありません。")
        else:
            st.error(err or "バケット一覧を取得できませんでした。")
    bucket = st.text_input("バケット名", value="ai-sandbox-test")
    valid_bucket = bool(re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket))
    if not valid_bucket:
        st.warning("バケット名は3～63文字の英小文字・数字・ピリオド・ハイフンで指定してください。")
    if st.button("📄 ファイル一覧を取得", disabled=not valid_bucket):
        code, out, err = awslocal(["s3", "ls", f"s3://{bucket}/"])
        if code == 0:
            st.code(out or "ファイルはありません。")
        else:
            st.error(err or "ファイル一覧を取得できませんでした。")
    uploaded = st.file_uploader("アップロードするファイルを選択", max_upload_size=10)
    if st.button("⬆ S3へアップロード", disabled=(uploaded is None or not valid_bucket)):
        if uploaded.size > 10 * 1024 * 1024:
            st.error("10MBを超えるファイルはアップロードできません。")
        else:
            filename = Path(uploaded.name).name
            if not filename or filename in (".", "..") or any(x in filename for x in ("/", "\\", "\n", "\r")):
                st.error("ファイル名が不正です。")
            else:
                with docker_operation() as acquired:
                    if not acquired:
                        st.warning("他の利用者がDocker操作中です。")
                        st.stop()
                    with tempfile.NamedTemporaryFile() as temp:
                        temp.write(uploaded.getvalue())
                        temp.flush()
                        code, out, err = run_command(["docker", "cp", temp.name, f"{LOCALSTACK_CONTAINER}:/tmp/sandbox-upload"], timeout=60)
                        if code == 0:
                            code, out, err = awslocal(["s3", "cp", "/tmp/sandbox-upload", f"s3://{bucket}/{filename}"])
                if code == 0:
                    st.success(f"{filename} をアップロードしました。")
                else:
                    st.error(err or "アップロードに失敗しました。")
# ==========================================
# S3 HTMLプレビュー
# ==========================================

if environment == "LocalStack":

    st.subheader("🌐 S3ホームページプレビュー")

    st.write(
        "LocalStackのS3に保存したindex.htmlを取得し、"
        "ホームページとして表示します。"
    )

    if st.button("🌐 S3のHTMLをプレビュー"):

        code, out, err = run_command(
            [
                "docker",
                "exec",
                LOCALSTACK_CONTAINER,
                "awslocal",
                "s3",
                "cp",
                "s3://ai-sandbox-test/index.html",
                "-"
            ],
            timeout=60
        )

        if code == 0:

            st.success(
                "S3からindex.htmlを取得しました！"
            )

            components.html(
                out,
                height=650,
                scrolling=True
            )

        else:

            st.error(
                "S3からHTMLを取得できませんでした。"
            )

            st.code(err)

st.divider()
st.caption("AWS検証用Sandboxです。認証機能はありません。8501番ポートはPrivateで利用してください。")

# ==========================================
# LocalStack EC2管理
# ==========================================

if environment == "LocalStack":

    st.subheader("③ EC2管理")

    st.info(
        "LocalStackのEC2 APIを利用した管理機能です。"
        "実際のLinux OS起動とは異なります。"
    )

    def ec2_command(args):
        return run_command(
            ["docker", "exec", "ai-sandbox-localstack",
             "awslocal", "ec2"] + args,
            timeout=60
        )

    # EC2一覧
    if st.button("📋 EC2インスタンス一覧"):
        code, out, err = ec2_command(["describe-instances"])
        if code == 0:
            data = json.loads(out)
            instances = []
            for reservation in data.get("Reservations", []):
                for instance in reservation.get("Instances", []):
                    instances.append({
                        "Instance ID": instance.get("InstanceId", ""),
                        "AMI": instance.get("ImageId", ""),
                        "タイプ": instance.get("InstanceType", ""),
                        "状態": instance.get("State", {}).get("Name", "不明"),
                        "プライベートIP": instance.get("PrivateIpAddress", "")
                    })
            if instances:
                st.dataframe(
                    instances,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("EC2インスタンスはありません。")
        else:
            st.error(err or out)

    # EC2作成
    if st.button("➕ EC2インスタンス作成"):
        with docker_operation() as acquired:
            if not acquired:
                st.warning("別のDocker操作が実行中です。")
                st.stop()

            # EC2作成
            code, out, err = ec2_command([
                "run-instances",
                "--image-id", "ami-12345678",
                "--instance-type", "t3.micro",
                "--count", "1"
            ])

            if code == 0:
                data = json.loads(out)
                instance_id = data["Instances"][0]["InstanceId"]
                # 同じロック内でUbuntuを作成
                linux_code, linux_out, linux_err = create_linux(instance_id)
            else:
                linux_code = None

        # ロック解放後に結果を表示
        if code != 0:
            st.error(err or out)
        elif linux_code == 0:
            st.success(
                f"EC2 {instance_id} とUbuntu Linuxを作成しました。"
            )
            st.json(data)
        else:
            st.warning(
                "EC2の作成は成功しましたが、Ubuntuの作成に失敗しました。"
            )
            st.code(linux_err or linux_out)
            st.info(f"状態不一致の可能性があります。Instance ID: {instance_id}")

    # 操作対象のインスタンスID
    instance_id = st.text_input(
        "操作対象のEC2インスタンスID",
        placeholder="i-xxxxxxxxxxxxxxxxx"
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        if st.button("▶ EC2起動"):
            if not instance_id:
                st.warning("インスタンスIDを入力してください。")
            else:
                with docker_operation() as acquired:
                    if not acquired:
                        st.warning("別のDocker操作が実行中です。")
                        st.stop()

                    code, out, err = ec2_command([
                        "start-instances",
                        "--instance-ids", instance_id
                    ])

                    if code == 0:
                        linux_code, linux_out, linux_err = start_linux(instance_id)

                if code != 0:
                    st.error(err or out)
                elif linux_code == 0:
                    st.success(
                        f"EC2 {instance_id} とUbuntuを起動しました。"
                    )
                else:
                    st.warning("EC2起動成功、Ubuntu起動失敗")
                    st.code(linux_err or linux_out)

    with col2:
        if st.button("⏹ EC2停止"):
            if not instance_id:
                st.warning("インスタンスIDを入力してください。")
            else:
                with docker_operation() as acquired:
                    if not acquired:
                        st.warning("別のDocker操作が実行中です。")
                        st.stop()

                    code, out, err = ec2_command([
                        "stop-instances",
                        "--instance-ids", instance_id
                    ])

                    if code == 0:
                        linux_code, linux_out, linux_err = stop_linux(instance_id)

                if code != 0:
                    st.error(err or out)
                elif linux_code == 0:
                    st.success(
                        f"EC2 {instance_id} とUbuntuを停止しました。"
                    )
                else:
                    st.warning("EC2停止成功、Ubuntu停止失敗")
                    st.code(linux_err or linux_out)

    with col3:
        if st.button("🗑 EC2削除"):
            if not instance_id:
                st.warning("インスタンスIDを入力してください。")
            else:
                with docker_operation() as acquired:
                    if not acquired:
                        st.warning("別のDocker操作が実行中です。")
                        st.stop()

                    code, out, err = ec2_command([
                        "terminate-instances",
                        "--instance-ids", instance_id
                    ])

                    if code == 0:
                        linux_code, linux_out, linux_err = delete_linux(instance_id)

                if code != 0:
                    st.error(err or out)
                elif linux_code == 0:
                    st.success(
                        f"EC2 {instance_id} を終了し、Ubuntuを削除しました。"
                    )
                else:
                    st.warning("EC2終了成功、Ubuntu削除失敗")
                    st.code(linux_err or linux_out)


# ==========================================
# Linux OS操作
# ==========================================

st.subheader("④ Linux OS操作")

st.info(
    "LocalStack EC2 Instance IDに対応するUbuntuコンテナを操作します。"
    "実際のAWS EC2仮想マシンではありません。"
)

linux_instance_id = st.text_input(
    "Linux操作対象のEC2 Instance ID",
    placeholder="i-xxxxxxxxxxxxxxxxx",
    key="linux_instance_id"
)

if st.button("🐧 Linux OS情報を表示"):

    if not linux_instance_id:
        st.warning("EC2 Instance IDを入力してください。")

    else:
        code, out, err = linux_info(linux_instance_id)

        if code == 0:
            st.success("Ubuntu LinuxのOS情報を取得しました。")
            st.code(out)
        else:
            st.error("Linux OS情報を取得できませんでした。")
            st.code(err or out)

st.write("### 🖥 Linuxシステム情報")

info_type = st.selectbox(
    "取得する情報",
    ["kernel", "memory", "disk", "files"],
    format_func=lambda x: {
        "kernel": "カーネル情報",
        "memory": "メモリ情報",
        "disk": "ディスク使用量",
        "files": "ファイル一覧"
    }[x]
)

if st.button("📊 システム情報を取得"):

    if not linux_instance_id:
        st.warning("EC2 Instance IDを入力してください。")

    else:
        code, out, err = linux_system_info(
            linux_instance_id,
            info_type
        )

        if code == 0:
            st.success("Linuxシステム情報を取得しました。")
            st.code(out)
        else:
            st.error("Linuxシステム情報を取得できませんでした。")
            st.code(err or out)

# ==========================================
# Linuxコマンド実行
# ==========================================

st.write("### 🐧 Linuxコマンド実行")

command_type = st.selectbox(
    "実行するコマンド",
    ["os", "hostname", "date", "process", "pwd", "tmp_files"],
    format_func=lambda x: {
        "os": "OS情報",
        "hostname": "ホスト名",
        "date": "現在日時",
        "process": "プロセス一覧",
        "pwd": "作業ディレクトリ",
        "tmp_files": "一時ファイル一覧"
    }[x]
)

if st.button("▶ Linuxコマンドを実行"):

    if not linux_instance_id:
        st.warning("EC2 Instance IDを入力してください。")

    else:
        code, out, err = linux_allowed_command(
            linux_instance_id,
            command_type
        )

        if code == 0:
            st.success("Linuxコマンドを実行しました。")
            st.code(out)
        else:
            st.error("Linuxコマンドの実行に失敗しました。")
            st.code(err or out)

# ==========================================
# EC2とUbuntuの状態比較
# ==========================================

st.write("### 🔄 EC2・Ubuntu状態比較")

if st.button("🔍 EC2とUbuntuの状態を確認"):

    if not linux_instance_id:
        st.warning("EC2 Instance IDを入力してください。")

    else:
        code, out, err = ec2_command([
            "describe-instances",
            "--instance-ids", linux_instance_id
        ])

        if code != 0:
            st.error("EC2の状態を取得できませんでした。")
            st.code(err or out)

        else:
            data = json.loads(out)

            instances = [
                instance
                for reservation in data.get("Reservations", [])
                for instance in reservation.get("Instances", [])
            ]

            if not instances:
                st.warning("EC2インスタンスが見つかりません。")

            else:
                ec2_state = instances[0].get(
                    "State", {}
                ).get("Name", "unknown")

                linux_state = linux_container_status(
                    linux_instance_id
                )

                st.write(f"EC2状態：**{ec2_state}**")
                st.write(f"Ubuntu状態：**{linux_state}**")

                matched = (
                    (ec2_state == "running" and linux_state == "running")
                    or
                    (ec2_state == "stopped" and linux_state == "exited")
                    or
                    (ec2_state == "terminated" and linux_state == "not_found")
                )

                if matched:
                    st.success("EC2とUbuntuの状態は一致しています。")
                else:
                    st.warning(
                        "EC2とUbuntuの状態が一致していません。"
                    )
