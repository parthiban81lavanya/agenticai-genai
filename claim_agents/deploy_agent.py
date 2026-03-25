import os
import subprocess
import sys

CONTAINER_NAME = "insurance_ai"
IMAGE_NAME = "insurance-ai:latest"
PORT = "5000"


# ---------------------------------------
# RUN COMMAND SAFELY
# ---------------------------------------
def run(cmd, ignore_error=False):
    print(f"\n> {cmd}")
    try:
        subprocess.run(cmd, shell=True, check=True)
    except subprocess.CalledProcessError as e:
        if ignore_error:
            print(" Ignored error:", e)
        else:
            print(" Command failed:", e)
            sys.exit(1)


# ---------------------------------------
# CHECK FILE EXISTS
# ---------------------------------------
def check_file(path, message):
    if not os.path.exists(path):
        print(f" {message}")
        sys.exit(1)


# ---------------------------------------
# MAIN DEPLOY
# ---------------------------------------
if __name__ == "__main__":

    print("\n Starting Deployment Pipeline...\n")

    # ---------------------------------------
    # STEP 1: CHECK ENV FILE (IMPORTANT)
    # ---------------------------------------
    if not os.path.exists(".env"):
        print(" .env file not found. Gemini API may fail.")
    else:
        print(" .env file detected")

    # ---------------------------------------
    # STEP 2: TRAIN MODEL
    # ---------------------------------------
    print("\n Training ML model...")
    check_file("ml/train_model.py", "Missing ML training script")
    run("python ml/train_model.py")

    # ---------------------------------------
    # STEP 3: STOP OLD CONTAINER
    # ---------------------------------------
    print("\n Stopping old container (if exists)...")
    run(f"docker stop {CONTAINER_NAME}", ignore_error=True)

    # ---------------------------------------
    # STEP 4: REMOVE OLD CONTAINER
    # ---------------------------------------
    print("\n Removing old container (if exists)...")
    run(f"docker rm {CONTAINER_NAME}", ignore_error=True)

    # ---------------------------------------
    # STEP 5: BUILD IMAGE
    # ---------------------------------------
    print("\n Building Docker image...")
    run(f"docker build -t {IMAGE_NAME} .")

    # ---------------------------------------
    # STEP 6: RUN CONTAINER (WITH ENV)
    # ---------------------------------------
    print("\n Running new container...")

    env_option = "--env-file .env" if os.path.exists(".env") else ""

    run(
        f"docker run -d -p {PORT}:5000 "
        f"{env_option} "
        f"--name {CONTAINER_NAME} {IMAGE_NAME}"
    )

    # ---------------------------------------
    # STEP 7: HEALTH CHECK
    # ---------------------------------------
    print("\n Checking container status...")
    run(f"docker ps | findstr {CONTAINER_NAME}" if os.name == "nt" else f"docker ps | grep {CONTAINER_NAME}", ignore_error=True)

    print("\n Deployment complete!")
    print(f" App running at: http://localhost:{PORT}")