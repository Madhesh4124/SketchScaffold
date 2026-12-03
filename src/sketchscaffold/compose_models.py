"""Strict Pydantic allowlist for generated Docker Compose documents."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

STUB_IMAGE = "ghcr.io/madhesh4124/sketchscaffold-stub:0.1.0"
REDIS_IMAGE = "redis:7.4.2-alpine"
POSTGRES_IMAGE = "postgres:17.2"
NETWORK_NAME = "sketchscaffold"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ComposeHealthcheck(StrictModel):
    test: list[str] = Field(min_length=2, max_length=5)
    interval: Literal["2s"]
    timeout: Literal["2s"]
    retries: Literal[15]
    start_period: Literal["5s"]


class ComposeService(StrictModel):
    image: str
    environment: dict[str, str] = Field(min_length=1)
    networks: list[Literal["sketchscaffold"]] = Field(min_length=1, max_length=1)
    read_only: bool
    cap_drop: list[Literal["ALL"]] = Field(min_length=1, max_length=1)
    security_opt: list[Literal["no-new-privileges:true"]] = Field(min_length=1, max_length=1)
    mem_limit: str
    cpus: str
    pids_limit: int = Field(ge=16, le=256)
    user: Literal["999:999"] | None = None
    tmpfs: list[str] = Field(min_length=1, max_length=2)
    volumes: list[str] = Field(default_factory=list, max_length=1)
    ports: list[str] = Field(default_factory=list, max_length=1)
    command: list[str] = Field(default_factory=list, max_length=3)
    healthcheck: ComposeHealthcheck

    @field_validator("image")
    @classmethod
    def require_known_pinned_image(cls, value: str) -> str:
        if value not in {STUB_IMAGE, REDIS_IMAGE, POSTGRES_IMAGE}:
            raise ValueError("image must be an approved, version-pinned service image")
        if (
            value.endswith(":latest")
            or "@sha256:" in value
            and not re.search(r"@sha256:[0-9a-f]{64}$", value)
        ):
            raise ValueError("image tag or digest must be pinned")
        return value

    @field_validator("mem_limit")
    @classmethod
    def validate_memory_limit(cls, value: str) -> str:
        if not re.fullmatch(r"(?:[1-9][0-9]*)(?:m|g)", value):
            raise ValueError("mem_limit must be a positive MiB or GiB value")
        return value

    @field_validator("cpus")
    @classmethod
    def validate_cpu_limit(cls, value: str) -> str:
        try:
            cpus = float(value)
        except ValueError as exc:
            raise ValueError("cpus must be a positive decimal") from exc
        if not 0 < cpus <= 2:
            raise ValueError("cpus must be greater than 0 and at most 2")
        return value

    @field_validator("tmpfs")
    @classmethod
    def validate_tmpfs(cls, values: list[str]) -> list[str]:
        allowed = {
            "/tmp:rw,noexec,nosuid,size=16m",
            "/tmp:rw,noexec,nosuid,size=32m",
            "/tmp:rw,noexec,nosuid,size=64m",
            "/var/run/postgresql:rw,noexec,nosuid,size=16m",
        }
        if any(value not in allowed for value in values) or len(set(values)) != len(values):
            raise ValueError("tmpfs is limited to bounded, noexec scratch space at /tmp")
        return values

    @field_validator("volumes")
    @classmethod
    def validate_named_data_volumes(cls, values: list[str]) -> list[str]:
        if any(
            not re.fullmatch(r"(?:redis|postgres)-[a-z][a-z0-9_-]{0,62}-data:/data", value)
            for value in values
        ):
            raise ValueError("only named data volumes mounted at /data are permitted")
        return values

    @field_validator("ports")
    @classmethod
    def validate_localhost_ports(cls, values: list[str]) -> list[str]:
        for value in values:
            match = re.fullmatch(r"127\.0\.0\.1:([1-9][0-9]{0,4}):([1-9][0-9]{0,4})", value)
            if not match or any(int(port) > 65535 for port in match.groups()):
                raise ValueError("published ports must bind to 127.0.0.1 and valid port numbers")
        return values

    @model_validator(mode="after")
    def validate_role_configuration(self) -> ComposeService:
        if not self.read_only:
            raise ValueError("all services must use a read-only root filesystem")
        if self.mem_limit not in {"128m", "256m", "512m"}:
            raise ValueError("memory limit exceeds the service allowlist")
        if self.image == STUB_IMAGE:
            if set(self.environment) != {"ROLE", "EDGES_JSON"}:
                raise ValueError("stub environment must contain only ROLE and EDGES_JSON")
            if self.environment["ROLE"] != "fastapi":
                raise ValueError("stub ROLE must be fastapi")
            if self.volumes or self.command or self.user is not None:
                raise ValueError("stub services cannot mount volumes or override commands")
            if self.healthcheck.test != [
                "CMD",
                "python",
                "-c",
                "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')",
            ]:
                raise ValueError("stub healthcheck must use the fixed local health endpoint")
        elif self.image == REDIS_IMAGE:
            if self.user != "999:999":
                raise ValueError("Redis must run as its unprivileged pinned-image user")
            if (
                set(self.environment) != {"ROLE", "REDIS_PASSWORD"}
                or self.environment["ROLE"] != "redis"
            ):
                raise ValueError("Redis environment does not match the fixed service configuration")
            if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", self.environment["REDIS_PASSWORD"]):
                raise ValueError("Redis password must be a bounded generated token")
            if self.command != [
                "redis-server",
                "--requirepass",
                self.environment["REDIS_PASSWORD"],
            ]:
                raise ValueError("Redis command must enable the generated password only")
            if len(self.volumes) != 1 or not self.volumes[0].startswith("redis-"):
                raise ValueError("Redis data must use a named volume mounted at /data")
            if self.healthcheck.test != [
                "CMD",
                "redis-cli",
                "-a",
                self.environment["REDIS_PASSWORD"],
                "ping",
            ]:
                raise ValueError("Redis healthcheck must use redis-cli ping")
        elif self.image == POSTGRES_IMAGE:
            if set(self.environment) != {
                "ROLE",
                "POSTGRES_DB",
                "POSTGRES_USER",
                "POSTGRES_PASSWORD",
                "PGDATA",
            }:
                raise ValueError(
                    "Postgres environment does not match the fixed service configuration"
                )
            if self.environment["ROLE"] != "postgres" or self.environment["PGDATA"] != "/data":
                raise ValueError("Postgres role and data directory must use their fixed values")
            if self.environment != {
                "ROLE": "postgres",
                "POSTGRES_DB": "sketchscaffold",
                "POSTGRES_USER": "sketchscaffold",
                "POSTGRES_PASSWORD": "sketchscaffold-local-only",
                "PGDATA": "/data",
            }:
                raise ValueError(
                    "Postgres credentials and database must use the fixed local values"
                )
            if len(self.volumes) != 1 or not self.volumes[0].startswith("postgres-"):
                raise ValueError("Postgres data must use a named volume mounted at /data")
            if self.user != "999:999":
                raise ValueError("Postgres must run as its unprivileged pinned-image user")
            if self.command:
                raise ValueError("Postgres command overrides are forbidden")
            if self.healthcheck.test != [
                "CMD-SHELL",
                "pg_isready -U sketchscaffold -d sketchscaffold",
            ]:
                raise ValueError("Postgres healthcheck must use pg_isready")
        return self


class ComposeNetwork(StrictModel):
    internal: Literal[True]


class ComposeVolumeOptions(StrictModel):
    type: Literal["tmpfs"]
    device: Literal["tmpfs"]
    o: Literal["size=64m,uid=999,gid=999,mode=0700"]


class ComposeVolume(StrictModel):
    driver: Literal["local"] | None = None
    driver_opts: ComposeVolumeOptions | None = None

    @model_validator(mode="after")
    def validate_volume_backend(self) -> ComposeVolume:
        if (self.driver is None) != (self.driver_opts is None):
            raise ValueError("local tmpfs volumes require both driver and driver_opts")
        return self


class ComposeDocument(StrictModel):
    services: dict[str, ComposeService] = Field(min_length=1, max_length=20)
    networks: dict[Literal["sketchscaffold"], ComposeNetwork]
    volumes: dict[str, ComposeVolume] = Field(default_factory=dict)

    @field_validator("services")
    @classmethod
    def validate_service_names(cls, values: dict[str, ComposeService]) -> dict[str, ComposeService]:
        if any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", name) for name in values):
            raise ValueError("service names must be simple lowercase identifiers")
        return values

    @model_validator(mode="after")
    def validate_references(self) -> ComposeDocument:
        if set(self.networks) != {"sketchscaffold"} or not self.networks["sketchscaffold"].internal:
            raise ValueError("all services must use the single internal network")
        if any(
            not re.fullmatch(r"(?:redis|postgres)-[a-z][a-z0-9_-]{0,62}-data", name)
            for name in self.volumes
        ):
            raise ValueError("only per-service Redis and Postgres named volumes are allowed")
        volume_uses = [
            (volume.split(":", 1)[0], service.image)
            for service in self.services.values()
            for volume in service.volumes
        ]
        used_volumes = {name for name, _image in volume_uses}
        if used_volumes != set(self.volumes):
            raise ValueError("declared volumes must be used and every used volume must be declared")
        if len(volume_uses) != len(used_volumes):
            raise ValueError("named data volumes must not be shared between services")
        for name, image in volume_uses:
            if (name.startswith("redis-") and image != REDIS_IMAGE) or (
                name.startswith("postgres-") and image != POSTGRES_IMAGE
            ):
                raise ValueError("named data volumes must match their database service image")
            volume = self.volumes[name]
            if image == POSTGRES_IMAGE:
                if volume.driver != "local" or volume.driver_opts is None:
                    raise ValueError("Postgres data volume must be a bounded, unprivileged tmpfs")
            elif volume.driver is not None or volume.driver_opts is not None:
                raise ValueError(
                    "Redis data volume must use the pinned image's owned data directory"
                )
        if any(set(service.networks) != {"sketchscaffold"} for service in self.services.values()):
            raise ValueError("all services must use the internal sketchscaffold network")
        return self
