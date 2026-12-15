"""SecForge AI: avaliações de segurança autorizadas para aplicações de IA."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("secforge-ai")
except PackageNotFoundError:  # pragma: no cover - execução sem instalação
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]
