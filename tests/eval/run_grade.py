import os
import subprocess
import sys
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

def generate_dummy_credentials(creds_path: Path):
    # Generate a valid PEM formatted private key
    private_key_obj = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048
    )
    pem_bytes = private_key_obj.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    private_key_pem = pem_bytes.decode("utf-8")
    
    dummy_creds = {
        "type": "service_account",
        "project_id": "dummy-project-id",
        "private_key_id": "dummy-key-id",
        "private_key": private_key_pem,
        "client_email": "dummy@dummy-project-id.iam.gserviceaccount.com",
        "client_id": "1234567890",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
        "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/dummy"
    }
    creds_path.write_text(json.dumps(dummy_creds), encoding="utf-8")

def main():
    # Set the dummy credentials paths to satisfy vertexai Client requirements
    creds_path = Path("tests/eval/dummy_credentials.json")
    if not creds_path.exists():
        generate_dummy_credentials(creds_path)
        
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(creds_path.resolve())
    os.environ["GOOGLE_CLOUD_PROJECT"] = "dummy-project-id"
    
    # Execute the agents-cli grading tool
    cmd = [
        "uvx", "--from", "google-agents-cli", "agents-cli", "eval", "grade",
        "--traces", "artifacts/traces/generated_traces.json",
        "--config", "tests/eval/eval_config.yaml"
    ]
    
    # Run the subcommand and propagate exit code
    res = subprocess.run(cmd, shell=True)
    sys.exit(res.returncode)

if __name__ == "__main__":
    main()
