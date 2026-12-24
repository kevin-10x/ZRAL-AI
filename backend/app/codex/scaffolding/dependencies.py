from dataclasses import dataclass
import re
from typing import Mapping


_PACKAGE_NAME = re.compile(
    r"^(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*$"
)
_EXACT_VERSION = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")


@dataclass(frozen=True, order=True)
class ResolvedDependency:
    name: str
    version: str


@dataclass(frozen=True)
class DependencyResolution:
    dependencies: tuple[ResolvedDependency, ...]

    def as_dict(self) -> dict[str, str]:
        return {item.name: item.version for item in self.dependencies}


class DependencyResolutionError(ValueError):
    pass


class DependencyResolver:
    """Merge pinned direct dependencies without installing packages or using a registry."""

    def resolve(
        self,
        *dependency_sets: Mapping[str, str],
    ) -> DependencyResolution:
        resolved: dict[str, str] = {}
        for dependency_set in dependency_sets:
            for name, version in dependency_set.items():
                if not _PACKAGE_NAME.fullmatch(name):
                    raise DependencyResolutionError(
                        f"Invalid package name '{name}'."
                    )
                if not _EXACT_VERSION.fullmatch(version):
                    raise DependencyResolutionError(
                        f"Dependency '{name}' must use an exact x.y.z version; got '{version}'."
                    )
                previous = resolved.get(name)
                if previous is not None and previous != version:
                    raise DependencyResolutionError(
                        f"Dependency '{name}' has conflicting pinned versions "
                        f"'{previous}' and '{version}'."
                    )
                resolved[name] = version

        return DependencyResolution(
            dependencies=tuple(
                ResolvedDependency(name, version)
                for name, version in sorted(resolved.items())
            )
        )
