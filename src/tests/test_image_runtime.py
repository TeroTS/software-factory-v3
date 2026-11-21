import json
import re
import subprocess
import tomllib
import unittest
from pathlib import Path


# Extract the repository's single-line/continued Dockerfile instructions, excluding comments and normalizing whitespace.
def dockerfile_instructions(text):
    source = "\n".join(
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ).replace("\\\n", " ")
    return [
        (keyword.upper(), " ".join(value.split()))
        for line in source.splitlines()
        for keyword, value in [line.split(maxsplit=1)]
    ]


class DockerfileInstructionTests(unittest.TestCase):
    # Comments are not build instructions; continuation/spacing changes are not contract changes.
    def test_only_active_instructions_are_checked(self):
        self.assertEqual(
            dockerfile_instructions(
                "# ARG CODEX_VERSION=wrong\n"
                "run echo ready \\\n"
                "  # COPY secret /image\n"
                "    && echo done\n\n"
                " COPY   src/worker   /opt/factory/src/worker\n"
            ),
            [
                ("RUN", "echo ready && echo done"),
                ("COPY", "src/worker /opt/factory/src/worker"),
            ],
        )
        self.assertEqual(dockerfile_instructions("# RUN install tools\n"), [])


# These are source-contract checks; make preflight verifies the built runtime and permissions.
class ImageRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[2]
        self.instructions = dockerfile_instructions(
            (self.root / "image/Dockerfile").read_text()
        )

    # Select one instruction kind without matching comments or unrelated Dockerfile directives.
    def instruction(self, keyword):
        return "\n".join(value for kind, value in self.instructions if kind == keyword)

    def test_image_declares_python313_startup_and_repository_commands(self):
        self.assertIn("dnf install -y python3.13 ", self.instruction("RUN"))
        self.assertIn(
            "ln -s /usr/bin/python3.13 /usr/local/bin/python3", self.instruction("RUN")
        )
        self.assertEqual(
            json.loads(self.instruction("CMD")),
            ["python3.13", "-m", "src.worker.server"],
        )
        self.assertIn(
            ("COPY", "src/__init__.py /opt/factory/src/__init__.py"), self.instructions
        )
        self.assertIn(("COPY", "src/worker /opt/factory/src/worker"), self.instructions)

    def test_image_declares_pinned_docker_for_factory_scripts(self):
        self.assertIn(("ARG", "DOCKER_VERSION=29.9.3"), self.instructions)
        self.assertIn(("ARG", "COMPOSE_VERSION=5.7.0"), self.instructions)
        self.assertIn("docker-${DOCKER_VERSION}.tgz", self.instruction("RUN"))
        self.assertIn(
            "v${COMPOSE_VERSION}/docker-compose-linux-aarch64", self.instruction("RUN")
        )
        self.assertIn("groupadd docker", self.instruction("RUN"))
        self.assertIn("usermod -aG docker factory", self.instruction("RUN"))
        self.assertIn("HOME=/home/factory", self.instruction("ENV"))
        self.assertEqual(self.instruction("USER"), "root")
        source = "\n".join(value for _, value in self.instructions)
        self.assertNotIn("AWS_REGION=", source)
        self.assertNotIn("AWS_DEFAULT_REGION=", source)
        self.assertNotIn("compose_experiment", source)
        self.assertNotIn("compose_probe", source)

    # Keep Codex's default pin in a build argument referenced by the installation instruction.
    def test_image_declares_codex_at_build_argument_version(self):
        self.assertIn(("ARG", "CODEX_VERSION=0.166.0"), self.instructions)
        self.assertIn('"@openai/codex@${CODEX_VERSION}"', self.instruction("RUN"))

    # Declare static policy packaging separately from credentials; preflight checks ownership.
    def test_image_declares_factory_codex_policy(self):
        root = self.root
        self.assertIn(
            ("COPY", "image/managed_config.toml /etc/codex/managed_config.toml"),
            self.instructions,
        )
        self.assertIn(
            "!image/managed_config.toml", (root / ".dockerignore").read_text()
        )
        config = tomllib.loads((root / "image/managed_config.toml").read_text())
        self.assertEqual(
            config,
            {
                "model": "us.openai.gpt-6.1-sol",
                "model_provider": "amazon-bedrock-runtime",
                "sandbox_mode": "workspace-write",
                "web_search": "disabled",
                "approval_policy": "never",
                "sandbox_workspace_write": {"network_access": True},
                "shell_environment_policy": {
                    "inherit": "all",
                    "ignore_default_excludes": True,
                },
            },
        )

    def test_factory_skill_sources_have_complete_local_references_and_metadata(self):
        root = Path(__file__).resolve().parents[2]
        bundle = root / "image/skills"
        expected = {"implement", "code-review", "pr", "tdd"}
        self.assertEqual({path.name for path in bundle.iterdir()}, expected)
        for name in expected:
            with self.subTest(skill=name):
                skill = bundle / name / "SKILL.md"
                text = skill.read_text()
                frontmatter = text.split("---", 2)[1]
                self.assertIn(f"name: {name}\n", frontmatter)
                self.assertRegex(frontmatter, r"description: .+")
                self.assertNotIn("disable-model-invocation: true", frontmatter)
                metadata = (bundle / name / "agents/openai.yaml").read_text()
                self.assertIn("interface:\n", metadata)
                self.assertNotIn("allow_implicit_invocation: false", metadata)
        implement = (bundle / "implement/agents/openai.yaml").read_text()
        self.assertIn("allow_implicit_invocation: true", implement)
        for path in bundle.rglob("*.md"):
            for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", path.read_text()):
                if "://" in target or target.startswith("#"):
                    continue
                resolved = (path.parent / target.split("#", 1)[0]).resolve()
                with self.subTest(source=path, reference=target):
                    self.assertTrue(resolved.is_relative_to(bundle))
                    self.assertTrue(resolved.is_file())

    def test_factory_skill_sources_are_not_git_ignored(self):
        root = Path(__file__).resolve().parents[2]
        included = [
            str(path.relative_to(root))
            for path in (root / "image/skills").rglob("*")
            if path.is_file()
        ]
        excluded = ".agents/skills/unrelated/SKILL.md"
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", "--stdin"],
            cwd=root,
            input="\n".join([*included, excluded]) + "\n",
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stdout.splitlines(), [excluded])

    def test_image_declares_only_locked_runtime_dependencies(self):
        root = self.root
        self.assertIn("python3.13-pip", self.instruction("RUN"))
        self.assertIn(
            ("COPY", "image/requirements.txt /opt/factory/image/requirements.txt"),
            self.instructions,
        )
        self.assertIn(
            "python3.13 -m pip install --no-cache-dir -r", self.instruction("RUN")
        )
        lock = tomllib.loads((root / "uv.lock").read_text())
        versions = {package["name"]: package["version"] for package in lock["package"]}
        requirements = (root / "image/requirements.txt").read_text()
        self.assertIn("boto3==", requirements)
        for line in requirements.splitlines():
            if line and not line.startswith((" ", "#")):
                name, version = line.split("==")
                self.assertEqual(version, versions[name])
        for name in ("ruff", "coverage", "aws-cdk-lib", "constructs"):
            self.assertNotIn(name + "==", requirements)
        self.assertIn("!image/requirements.txt", (root / ".dockerignore").read_text())


if __name__ == "__main__":
    unittest.main()
