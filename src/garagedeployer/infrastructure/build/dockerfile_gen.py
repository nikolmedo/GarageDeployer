"""Smart Dockerfile generation from generated project code.

Given the in-memory `result_code` map produced by the code-generation engine
(Phase 3), this module detects the project's framework and emits a
production-grade, multi-stage Dockerfile: layer-caching-friendly ordering
(dependency manifest copied before full source), a non-root runtime user, and
a `HEALTHCHECK` instruction.
"""

from enum import Enum


class Framework(str, Enum):
    """Detected application framework/runtime, used to pick a Dockerfile template."""

    NODE = "node"
    PYTHON = "python"
    GO = "go"
    STATIC = "static"


_DEFAULT_PORTS: dict[Framework, int] = {
    Framework.NODE: 3000,
    Framework.PYTHON: 8000,
    Framework.GO: 8080,
    Framework.STATIC: 8080,
}


def detect_framework(result_code: dict[str, str]) -> Framework:
    """Detect the project's framework from the presence of well-known manifest files."""
    if "go.mod" in result_code:
        return Framework.GO
    if "package.json" in result_code:
        return Framework.NODE
    if "requirements.txt" in result_code or "pyproject.toml" in result_code:
        return Framework.PYTHON
    return Framework.STATIC


def generate_dockerfile(framework: Framework, result_code: dict[str, str], port: int) -> str:
    """Dispatch to the per-framework Dockerfile template builder."""
    if framework is Framework.NODE:
        return _generate_node_dockerfile(result_code, port)
    if framework is Framework.PYTHON:
        return _generate_python_dockerfile(result_code, port)
    if framework is Framework.GO:
        return _generate_go_dockerfile(port)
    return _generate_static_dockerfile(port)


def _is_next_js(result_code: dict[str, str]) -> bool:
    return '"next"' in result_code.get("package.json", "")


def _generate_node_dockerfile(result_code: dict[str, str], port: int) -> str:
    if _is_next_js(result_code):
        build_command = "npm run build"
        cmd_json = '"npm", "start"'
    else:
        build_command = "true"
        cmd_json = '"node", "index.js"'

    return f"""FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --omit=dev

FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci
COPY . .
RUN {build_command}

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production PORT={port}
RUN addgroup -S appgroup && adduser -S appuser -G appgroup
COPY --from=deps /app/node_modules ./node_modules
COPY --from=builder /app/. ./.
COPY --chown=appuser:appgroup package.json ./
USER appuser
EXPOSE {port}
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \\
  CMD node -e "require('http').get('http://localhost:{port}/',r=>process.exit(r.statusCode<500?0:1)).on('error',()=>process.exit(1))"
CMD [{cmd_json}]
"""


def _detect_python_entrypoint(result_code: dict[str, str]) -> tuple[str, str]:
    """Return (framework, module:attr) for a Python project.

    `framework` is one of "fastapi" / "flask". Defaults to ("fastapi", "main:app")
    when no matching entrypoint is found.
    """
    for rel_path, content in result_code.items():
        if not rel_path.endswith(".py"):
            continue
        if "FastAPI(" in content:
            return "fastapi", _module_attr(rel_path)
        if "Flask(" in content:
            return "flask", _module_attr(rel_path)
    return "fastapi", "main:app"


def _module_attr(rel_path: str) -> str:
    module = rel_path[: -len(".py")].replace("/", ".").replace("\\", ".")
    return f"{module}:app"


def _generate_python_dockerfile(result_code: dict[str, str], port: int) -> str:
    framework, module_attr = _detect_python_entrypoint(result_code)
    if framework == "fastapi":
        cmd_json = f'"uvicorn", "{module_attr}", "--host", "0.0.0.0", "--port", "{port}"'
    else:
        cmd_json = f'"gunicorn", "-b", "0.0.0.0:{port}", "{module_attr}"'

    return f"""FROM python:3.12-slim AS builder
WORKDIR /app
COPY requirements.txt* pyproject.toml* ./
RUN pip install --no-cache-dir --user -r requirements.txt || pip install --no-cache-dir --user .
COPY . .

FROM python:3.12-slim AS runner
WORKDIR /app
RUN useradd -m -u 1000 appuser
COPY --from=builder /root/.local /home/appuser/.local
COPY --from=builder /app .
ENV PATH=/home/appuser/.local/bin:$PATH PORT={port}
USER appuser
EXPOSE {port}
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \\
  CMD python -c "import urllib.request as u;u.urlopen('http://localhost:{port}/health',timeout=3)"
CMD [{cmd_json}]
"""


def _generate_go_dockerfile(port: int) -> str:
    return f"""FROM golang:1.22-alpine AS builder
WORKDIR /app
COPY go.mod go.sum* ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o /app/server .

FROM alpine:3.20 AS runner
WORKDIR /app
RUN apk add --no-cache ca-certificates wget && addgroup -S app && adduser -S app -G app
COPY --from=builder /app/server .
USER app
EXPOSE {port}
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \\
  CMD wget -qO- http://localhost:{port}/health || exit 1
CMD ["./server"]
"""


def _generate_static_dockerfile(port: int) -> str:
    return f"""FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY . /usr/share/nginx/html
EXPOSE {port}
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \\
  CMD wget -qO- http://localhost:{port}/ || exit 1
"""
