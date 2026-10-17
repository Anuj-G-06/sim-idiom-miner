# One image per Python version: the rule-writing agent at that release.
#
#   /usr/local/bin/python<v>   the release's own interpreter (python_tool runs code with it)
#   /opt/agent                 the agent's runtime: Python 3.12.15 via uv (same in every image), Strands, boto3, ast-grep
#   /pydocs                    that release's PEPs and examples, and nothing else
#   /rules                     where the agent writes its rules (mounted at run time)
#
# Built by docker/build.sh, which supplies a context holding only pydocs/<v>
# and the base image pinned by digest (python:<v>-slim@sha256:...).

ARG BASE=python:3.12-slim
FROM ${BASE}
ARG PYTHON_VERSION

COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/uv-python UV_NO_CACHE=1
RUN uv venv --managed-python --python 3.12.15 /opt/agent \
 && uv pip install --python /opt/agent/bin/python \
      strands-agents==1.59.0 boto3==1.43.111 ast-grep-py==0.50.0 pydantic==2.13.5 pyyaml==6.0.3

COPY pydocs/ /pydocs/

RUN useradd --create-home agent && mkdir /rules && chown agent /rules
USER agent
WORKDIR /home/agent
ENV PYTHON_VERSION=${PYTHON_VERSION} TARGET_PYTHON=/usr/local/bin/python${PYTHON_VERSION}
