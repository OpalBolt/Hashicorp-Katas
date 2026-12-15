---
icon: material/rocket-launch-outline
---

# Local setup

The guide uses Podman, mise, and a local AWS target. The target is safe to
repeat, but it does not prove real AWS behavior.

## Install the tools

Install:

- [Podman](https://podman.io/docs/installation)
- [podman-compose](https://github.com/containers/podman-compose) 1.3.0 or later
- [mise](https://mise.jdx.dev/installing-mise.html)

The container tasks use rootless Podman and the `podman-compose` provider.
They do not require Docker or membership in the Docker group.

From the repository root, install the pinned Terraform, Vault, AWS CLI,
Python, and MkDocs tools:

```bash
mise install
```

## Start the local services

Run:

```bash
mise run setup
```

This starts and checks Floci on `localhost:4566`, Floci UI on
<http://localhost:4500>, and PostgreSQL on `localhost:5432`. It creates no
AWS resources and seeds no data.

The setup does not mount a container engine socket. Floci services that start
other containers, such as Lambda and RDS, need extra configuration. For rootless
Podman, see [Floci's Podman guide](https://floci.io/floci/configuration/docker/#running-on-podman-rootless).
Socket access lets Floci control your containers. Grant it only to an image you
trust.

Stop the services and remove their local PostgreSQL data with:

```bash
mise run stop
```

## Docker fallback

If you cannot use Podman, install [Docker](https://docs.docker.com/engine/install/)
and the [Docker Compose plugin](https://docs.docker.com/compose/install/linux/).
Select Docker in every shell that runs container tasks:

```bash
export CONTAINER_ENGINE=docker
```

The tasks run Docker commands through `sudo`, not through Docker group
membership. Do not run `mise` or Terraform with `sudo`. For manual commands,
use `sudo docker`, for example. Docker commands run with root privileges.

```bash
sudo docker compose ps
```

Podman and Docker have separate containers and volumes. Keep the same engine
for setup, start, stop, and customer tasks. Before switching an existing Docker
training environment to Podman, stop its containers without deleting volumes:

```bash
sudo docker compose down
```

Run this from the repository root. If you also started the customer environment
with Docker, stop it without deleting its volumes:

```bash
sudo docker compose --project-name "mossvale-supply-$(id -u)" \
  -f submissions/capstone/code/mossvale-supply/compose.yml down
```

Keep its volumes and working copy if you need the data later.

## Configure the AWS tools

With a real AWS account, you would create an access key and export it. Floci
accepts any key, so the guide uses test values for the local target. Copy the
example file once from the repository root:

```bash
cp .env.example .env
```

`.env` holds the four test values `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
`AWS_REGION`, and `AWS_ENDPOINT_URL`. Git ignores `.env`. Never commit it.

!!! warning "Use these values only for Floci"
    Use session values only for training. Run `katas-off` (or open a new shell)
    before working with a real AWS account. Never put a real access key in
    `submissions/`.

### Configure the Terraform AWS provider

Floci uses the standard `hashicorp/aws` provider, not a separate provider.
It needs provider settings beyond the environment values that `.env` sets.
Configure these before the first Terraform plan, not only when troubleshooting.

Use the [Floci Terraform guide](https://floci.io/floci/getting-started/terraform/)
as the configuration reference:

- Skip credential validation, EC2 metadata checks, and account ID lookup with
  `skip_credentials_validation`, `skip_metadata_api_check`, and
  `skip_requesting_account_id`.
- Enable path-style S3 requests with `s3_use_path_style`.
- Set an endpoint override to `http://localhost:4566` for every AWS service
  your configuration uses.

Write the provider configuration yourself and pin its version in Terraform 01.
If you later use an S3 backend, configure it separately.
AWS provider settings do not configure Terraform's backend.

## Start a session

Start the training containers with `mise run setup` first. From the repository
root, activate a work session in your current bash or zsh shell:

```bash
source scripts/session.sh
```

The session script loads `.env`, puts the capture wrapper `tfw` on PATH, and
refuses to activate unless the training containers are running. It activates in
the shell you run it from, so your own environment, tools, and history stay as
they are.

While the session is active, the `.env` values override any real AWS
credentials in that shell. Run `katas-off` to deactivate it: `tfw` leaves PATH
and the AWS values from before the session come back.

With the session active, run Terraform through the wrapper:

```bash
tfw plan
tfw apply
```

Each command lands in your slice's `evidence/capture.jsonl` with its time,
working folder, exit status, and output. Run `tfw` from inside your slice
folder; anywhere else, the wrapper warns and records nothing. `tfw`
never replaces `terraform` on PATH. It refuses to record commands that print
secrets in clear text, and the refusal message names why. Safe inspection means
`tfw state list`, `tfw show`, and targeted checks; the wrapper refuses
`state pull`, `state show`, and `-json` output because they print secrets in
clear text. See [How grading works](grading.md#evidence-format) for the
evidence contract.

`AWS_ENDPOINT_URL` points AWS requests at Floci. Run the AWS CLI through the
wrapper as well:

```bash
tfw aws s3 ls
```

This lists buckets in Floci, not in AWS. You can browse resources in the
[Floci UI](http://localhost:4500).
