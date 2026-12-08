"""Safely prepare and register a Codverts Django connector."""

import argparse
import os
import shutil
from tempfile import TemporaryDirectory
import hashlib
import hmac
import re
import zipfile
from email.parser import BytesParser
import json
import subprocess
import sys
from pathlib import Path


class InstallerError(Exception):
    pass


def detect_environment(python):
    probe = (
        "import django, sys, json; "
        "print(json.dumps({"
        "'python': list(sys.version_info[:3]), "
        "'django': list(django.VERSION)"
        "}))"
    )

    try:
        result = subprocess.run(
            [str(python), "-I", "-c", probe],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        return json.loads(result.stdout)
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
    ):
        raise InstallerError(
            "Could not inspect the target Python and Django environment."
        ) from None


def select_variant(environment, allow_legacy=False):
    python = tuple(environment["python"])
    django = tuple(environment["django"])

    if python[:2] < (3, 10):
        raise InstallerError("Python 3.10 or newer is required.")

    if (5, 2) <= django[:2] < (7, 0) and django[3] == "final":
        return "standard"

    if django[:4] == (4, 1, 5, "final"):
        if allow_legacy:
            return "legacy.django415"

        raise InstallerError(
            "Django 4.1.5 requires explicit --allow-legacy approval."
        )

    raise InstallerError("Unsupported Django version.")


def select_wheel(wheel_dir, variant):
    wheel_dir = Path(wheel_dir)

    if not wheel_dir.is_dir():
        raise InstallerError("Connector wheel directory does not exist.")

    if variant == "standard":
        pattern = "codverts_django_connector-*-py3-none-any.whl"
        candidates = [
            path for path in wheel_dir.glob(pattern)
            if "+" not in path.name and path.is_file()
        ]
    elif variant == "legacy.django415":
        pattern = "codverts_django_connector-*+legacy.django415-py3-none-any.whl"
        candidates = [
            path for path in wheel_dir.glob(pattern)
            if path.is_file()
        ]
    else:
        raise InstallerError("Unknown connector package variant.")

    if not candidates:
        raise InstallerError("No compatible connector wheel was found.")

    if len(candidates) != 1:
        raise InstallerError(
            "Multiple compatible wheels found. Supply a directory "
            "containing only one release of each variant."
        )

    return candidates[0].resolve()


def verify_wheel(wheel, variant, expected_sha256):
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256):
        raise InstallerError("Invalid SHA256 checksum.")

    try:
        digest = hashlib.sha256()

        with wheel.open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)

        if not hmac.compare_digest(
            digest.hexdigest(), expected_sha256.lower()
        ):
            raise InstallerError("Connector wheel checksum mismatch.")

        with zipfile.ZipFile(wheel) as archive:
            candidates = [
                name for name in archive.namelist()
                if name.endswith(".dist-info/METADATA")
            ]

            if len(candidates) != 1:
                raise InstallerError("Invalid connector wheel metadata.")

            metadata = BytesParser().parsebytes(
                archive.read(candidates[0])
            )

    except (OSError, zipfile.BadZipFile, RuntimeError):
        raise InstallerError(
            "Could not read connector wheel."
        ) from None

    name = metadata.get("Name", "").lower().replace("_", "-")
    version = metadata.get("Version", "")
    dependencies = metadata.get_all("Requires-Dist", [])
    dependencies = [value.replace(" ", "").lower() for value in dependencies]

    if name != "codverts-django-connector":
        raise InstallerError("Unexpected connector package name.")

    if metadata.get("Requires-Python") != ">=3.10":
        raise InstallerError("Unexpected Python compatibility metadata.")

    if variant == "standard":
        valid = (
            re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", version)
            and dependencies in (
                ["django>=5.2,<7"],
                ["django<7,>=5.2"],
            )
        )
    elif variant == "legacy.django415":
        valid = (
            re.fullmatch(
                r"[0-9]+[.][0-9]+[.][0-9]+[+]legacy[.]django415",
                version,
            )
            and dependencies == ["django==4.1.5"]
        )
    else:
        valid = False

    if not valid:
        raise InstallerError("Connector wheel compatibility metadata mismatch.")

    expected_filename = (
        f"codverts_django_connector-{version}-py3-none-any.whl"
    )

    if wheel.name != expected_filename:
        raise InstallerError("Connector wheel filename does not match metadata.")

    return version


def installed_connector_version(python):
    probe = (
        "from importlib.metadata import version, PackageNotFoundError\n"
        "try:\n"
        "    print(version('codverts-django-connector'))\n"
        "except PackageNotFoundError:\n"
        "    print('NOT_INSTALLED')\n"
    )

    try:
        result = subprocess.run(
            [str(python), "-I", "-c", probe],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        raise InstallerError(
            "Could not inspect existing connector installation."
        ) from None

    version = result.stdout.strip()
    return None if version == "NOT_INSTALLED" else version


def require_virtual_environment(python):
    probe = (
        "import sys, json; "
        "print(json.dumps({"
        "'prefix': sys.prefix, "
        "'base_prefix': sys.base_prefix"
        "}))"
    )

    try:
        result = subprocess.run(
            [str(python), "-I", "-c", probe],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )

        environment = json.loads(result.stdout)

    except (OSError, subprocess.SubprocessError, ValueError):
        raise InstallerError(
            "Could not verify the target virtual environment."
        ) from None

    if environment["prefix"] == environment["base_prefix"]:
        raise InstallerError(
            "Package installation requires a dedicated virtual environment."
        )

    config = Path(environment["prefix"]) / "pyvenv.cfg"

    try:
        settings = {}

        for line in config.read_text().splitlines():
            key, separator, value = line.partition("=")

            if separator:
                settings[key.strip().lower()] = value.strip().lower()

    except OSError:
        raise InstallerError(
            "Could not verify virtual environment configuration."
        ) from None

    if settings.get("include-system-site-packages") != "false":
        raise InstallerError(
            "Virtual environments inheriting system packages are not supported."
        )


def run_pip(python, arguments):
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("PIP_", "PYTHON"))
    }

    environment["PIP_CONFIG_FILE"] = os.devnull

    try:
        subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "--require-virtualenv",
                "--disable-pip-version-check",
                *arguments,
            ],
            env=environment,
            check=True,
            timeout=180,
        )
    except (OSError, subprocess.SubprocessError):
        raise InstallerError(
            "Package operation failed. Inspect the target environment."
        ) from None


def install_wheel(python, wheel, variant, checksum, environment):
    require_virtual_environment(python)

    existing = installed_connector_version(python)

    if existing is not None:
        raise InstallerError(
            f"Connector version {existing} is already installed. "
            "Automatic replacement is not permitted."
        )

    run_pip(python, ["check"])

    with TemporaryDirectory(prefix="codverts-install-") as directory:
        private_wheel = Path(directory) / wheel.name

        try:
            shutil.copyfile(wheel, private_wheel)
            private_wheel.chmod(0o600)
        except OSError:
            raise InstallerError(
                "Could not prepare private installation artifact."
            ) from None

        version = verify_wheel(private_wheel, variant, checksum)

        run_pip(
            python,
            [
                "install",
                "--no-index",
                "--no-deps",
                "--no-user",
                "--no-cache-dir",
                str(private_wheel),
            ],
        )

    if installed_connector_version(python) != version:
        raise InstallerError(
            "Installed connector version could not be verified."
        )

    if detect_environment(python) != environment:
        raise InstallerError(
            "Target Python or Django version changed unexpectedly."
        )

    run_pip(python, ["check"])

    return version


def prepare_credentials(
    python, manage_py, deployment, output, enable_password_changes=False
):
    manage_py = manage_py.resolve()
    output = output.absolute()

    if not manage_py.is_file():
        raise InstallerError("Django manage.py was not found.")

    if not 1 <= deployment <= 2**63 - 1:
        raise InstallerError("Invalid deployment ID.")

    if not output.parent.is_dir():
        raise InstallerError("Credential directory does not exist.")

    if output.parent.stat().st_mode & 0o077:
        raise InstallerError("Credential directory must be private (0700).")

    if output.exists() or output.is_symlink():
        raise InstallerError("Existing credential files cannot be overwritten.")

    if installed_connector_version(python) is None:
        raise InstallerError("Install the connector package first.")

    command = [
        str(python),
        "-E",
        "-s",
        str(manage_py),
        "register_codverts_connector",
        str(deployment),
        "--prepare",
        str(output),
    ]

    if enable_password_changes:
        command.append("--enable-password-changes")

    try:
        subprocess.run(
            command,
            cwd=manage_py.parent,
            check=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        raise InstallerError(
            "Credential preparation failed. Inspect the target application."
        ) from None

    if not output.is_file() or output.stat().st_mode & 0o077:
        raise InstallerError("Private credential file could not be verified.")

    return output


def check_application(
    python, manage_py, mount="/connect",
    shared_admin=False, allow_legacy=False
):
    manage_py = manage_py.resolve()

    if not manage_py.is_file():
        raise InstallerError("Django manage.py was not found.")

    if installed_connector_version(python) is None:
        raise InstallerError("Install the connector package first.")

    if (
        not re.fullmatch(r"(?:/[A-Za-z0-9_-]+)+", mount)
        or len(mount) > 120
    ):
        raise InstallerError("Invalid connector mount path.")

    command = [
        str(python),
        "-E",
        "-s",
        str(manage_py),
        "check_codverts_connector",
        "--mount",
        mount,
    ]

    if shared_admin:
        command.append("--shared-admin")

    if allow_legacy:
        command.append("--allow-legacy")

    try:
        subprocess.run(
            command,
            cwd=manage_py.parent,
            check=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        raise InstallerError(
            "Application preflight failed. Resolve the reported issues."
        ) from None


def register_application(
    python, manage_py, deployment, ops_origin,
    mount="/connect", token_file=None, allow_legacy=False
):
    manage_py = manage_py.resolve()

    if not manage_py.is_file():
        raise InstallerError("Django manage.py was not found.")

    if not 1 <= deployment <= 2**63 - 1:
        raise InstallerError("Invalid deployment ID.")

    if installed_connector_version(python) is None:
        raise InstallerError("Install the connector package first.")

    if (
        not re.fullmatch(r"(?:/[A-Za-z0-9_-]+)+", mount)
        or len(mount) > 120
    ):
        raise InstallerError("Invalid connector mount path.")

    from urllib.parse import urlsplit

    try:
        origin = urlsplit(ops_origin)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.username is not None
            or origin.password is not None
            or origin.path not in ("", "/")
            or origin.query
            or origin.fragment
            or origin.port not in (None, 443)
        ):
            raise ValueError
    except ValueError:
        raise InstallerError(
            "Provide a trusted Ops HTTPS origin without a path or credentials."
        ) from None

    command = [
        str(python),
        "-E",
        "-s",
        str(manage_py),
        "register_codverts_connector",
        str(deployment),
        "--ops-origin",
        ops_origin,
        "--mount",
        mount,
        "--shared-admin",
    ]

    if allow_legacy:
        command.append("--allow-legacy")

    if token_file is not None:
        token_file = token_file.absolute()

        if (
            token_file.is_symlink()
            or not token_file.is_file()
            or token_file.stat().st_mode & 0o077
        ):
            raise InstallerError("Installer token file must be private.")

        command.extend(["--token-file", str(token_file)])

    try:
        subprocess.run(
            command,
            cwd=manage_py.parent,
            check=True,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError):
        raise InstallerError(
            "Registration failed or could not be confirmed. "
            "Check the connection in Codverts Ops before retrying."
        ) from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--python",
        required=True,
        type=Path,
        help="Python executable in the target application's environment.",
    )

    parser.add_argument(
        "--allow-legacy",
        action="store_true",
        help="Permit an approved Django 4.1.5 compatibility pilot.",
    )

    parser.add_argument(
        "--wheel-dir",
        type=Path,
        help="Directory containing trusted connector wheels.",
    )

    parser.add_argument(
        "--sha256",
        help="Expected SHA256 checksum from a trusted release source.",
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Explicitly authorize connector package installation.",
    )

    parser.add_argument("--manage-py", type=Path)
    parser.add_argument("--deployment", type=int)
    parser.add_argument("--prepare", type=Path)
    parser.add_argument(
        "--enable-password-changes",
        action="store_true",
    )

    parser.add_argument("--check", action="store_true")
    parser.add_argument("--mount")
    parser.add_argument("--shared-admin", action="store_true")

    parser.add_argument("--register", action="store_true")
    parser.add_argument("--ops-origin")
    parser.add_argument("--token-file", type=Path)

    args = parser.parse_args()

    try:
        environment = detect_environment(args.python.absolute())
        variant = select_variant(environment, args.allow_legacy)
        if args.register:
            if (
                args.apply or args.check
                or args.prepare is not None
                or args.wheel_dir or args.sha256
                or args.enable_password_changes
            ):
                raise InstallerError(
                    "Registration must be run as a separate operation."
                )

            if (
                args.manage_py is None
                or args.deployment is None
                or not args.ops_origin
            ):
                raise InstallerError(
                    "--register requires --manage-py, "
                    "--deployment and --ops-origin."
                )

            register_application(
                args.python.absolute(),
                args.manage_py,
                args.deployment,
                args.ops_origin,
                args.mount if args.mount is not None else "/connect",
                args.token_file,
                args.allow_legacy,
            )

            print("Installer registration completed successfully.")
            return

        if args.ops_origin is not None or args.token_file is not None:
            raise InstallerError(
                "--ops-origin and --token-file require --register."
            )

        if args.check:
            if (
                args.apply or args.prepare is not None
                or args.wheel_dir or args.sha256
                or args.deployment is not None
                or args.enable_password_changes
            ):
                raise InstallerError(
                    "Preflight must be run separately from installation "
                    "and credential preparation."
                )

            if args.manage_py is None:
                raise InstallerError("--check requires --manage-py.")

            check_application(
                args.python.absolute(),
                args.manage_py,
                args.mount if args.mount is not None else "/connect",
                args.shared_admin,
                args.allow_legacy,
            )

            print("Installer preflight completed successfully.")
            print("Remote registration remains pending.")
            return

        if args.mount is not None or args.shared_admin:
            raise InstallerError(
                "--mount and --shared-admin require --check."
            )

        if args.prepare is not None:
            if args.apply or args.wheel_dir or args.sha256:
                raise InstallerError(
                    "Preparation must be run separately from package installation."
                )

            if args.manage_py is None or args.deployment is None:
                raise InstallerError(
                    "--prepare requires --manage-py and --deployment."
                )

            prepare_credentials(
                args.python.absolute(),
                args.manage_py,
                args.deployment,
                args.prepare,
                args.enable_password_changes,
            )

            print("Credential preparation completed.")
            print("Application configuration and registration remain pending.")
            return

        if (
            args.manage_py is not None
            or args.deployment is not None
            or args.enable_password_changes
        ):
            raise InstallerError(
                "Credential preparation arguments require --prepare."
            )

        wheel = (
            select_wheel(args.wheel_dir, variant)
            if args.wheel_dir is not None
            else None
        )
        verified_version = None

        if args.sha256:
            if wheel is None:
                raise InstallerError("--sha256 requires --wheel-dir.")

            verified_version = verify_wheel(
                wheel, variant, args.sha256
            )

        installed_version = None

        if args.apply:
            if wheel is None or verified_version is None:
                raise InstallerError(
                    "--apply requires --wheel-dir and --sha256."
                )

            installed_version = install_wheel(
                args.python.absolute(),
                wheel,
                variant,
                args.sha256,
                environment,
            )

    except InstallerError as error:
        parser.exit(1, f"Installation check failed: {error}\n")

    print("Codverts Connector - Environment Check")
    print("Python:", ".".join(map(str, environment["python"])))
    print("Django:", ".".join(map(str, environment["django"][:3])))
    print("Connector variant:", variant)

    if wheel is not None:
        print("Selected wheel:", wheel.name)

        if verified_version is not None:
            print("Package version:", verified_version)
            print("Wheel integrity and metadata: verified")
        else:
            print("Wheel integrity: not verified")



    if variant == "legacy.django415":
        print("WARNING: Django 4.1.5 is no longer security-supported.")

    print("Environment compatibility check passed.")
    if installed_version is not None:
        print("Connector installed:", installed_version)
        print("Existing Django version preserved.")
        print("Package dependency checks passed.")
        print("Application configuration and registration remain pending.")
    else:
        print("No installation or configuration changes were made.")


if __name__ == "__main__":
    main()
