"""Run a complete application release, then enroll its connector in Codverts Ops."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


CONNECTOR_ENV_PREFIXES = (
    "CODVERTS_DISCOVERY_SECRET",
    "CODVERTS_ENROLLMENT_RESET_SECRET",
    "CODVERTS_RESET_SECRET_",
    "CODVERTS_RESET_STAGING_SECRET",
    "CODVERTS_RESET_DEPLOYMENTS_FILE",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__, usage="%(prog)s --apply DEPLOYMENT_ID -- RELEASE_COMMAND [ARGS...]")
    parser.add_argument("--apply", action="store_true", help="Confirm the release runner will apply and restart the application.")
    parser.add_argument("deployment_id", type=int)
    if "--" not in sys.argv:
        parser.parse_args()
        parser.error("Provide the complete application release command after --.")
    separator = sys.argv.index("--")
    args = parser.parse_args(sys.argv[1:separator])
    release = sys.argv[separator + 1:]
    if not args.apply or not release or not 1 <= args.deployment_id <= 2**63 - 1:
        parser.error("Specify --apply, a valid deployment ID, and the complete release command.")
    if any(argument.split("=")[0] in {"--dry-run", "--check-only"} for argument in release[1:]):
        parser.error("Enrollment requires an applied release.")

    backend = Path(__file__).resolve().parents[1] / "backend"
    python = backend / "venv/bin/python"
    if not python.is_file() or not (backend / "manage.py").is_file():
        parser.error("Set up the Codverts Ops backend environment before running a release.")
    manifest = os.environ.get("CODVERTS_RESET_DEPLOYMENTS_FILE")
    if not manifest or not Path(manifest).is_file():
        parser.error("Configure CODVERTS_RESET_DEPLOYMENTS_FILE before running a release.")

    enrollment_environment = {**os.environ, "CODVERTS_RESET_DEPLOYMENTS_FILE": str(Path(manifest).resolve())}
    enrollment = [str(python), "manage.py", "sync_managed_accounts", str(args.deployment_id), "--configured"]
    preflight = subprocess.run([*enrollment, "--validate-config"], cwd=backend, env=enrollment_environment, check=False)
    if preflight.returncode:
        sys.exit("Enrollment configuration failed. The application release was skipped.")

    release_environment = {
        name: value for name, value in os.environ.items() if not name.startswith(CONNECTOR_ENV_PREFIXES)
    }
    try:
        status = subprocess.run(release, env=release_environment, check=False).returncode
    except OSError:
        sys.exit("Could not start the release command. Enrollment was skipped.")
    if status:
        print("The application release failed. Enrollment was skipped.", file=sys.stderr)
        sys.exit(status if status > 0 else 128 - status)

    saved = subprocess.run(enrollment, cwd=backend, env=enrollment_environment, check=False)
    if saved.returncode:
        print("The application released, but connector enrollment failed. Rerun enrollment after fixing the connection.",
              file=sys.stderr)
        sys.exit(saved.returncode if saved.returncode > 0 else 128 - saved.returncode)


if __name__ == "__main__":
    main()
