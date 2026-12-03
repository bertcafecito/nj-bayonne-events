# Official Microsoft Dev Containers Python 3.12 development image.
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# The base image provides Git, curl, CA certificates, and the OpenSSH client.
RUN dpkg-query --list git curl ca-certificates openssh-client

USER vscode
