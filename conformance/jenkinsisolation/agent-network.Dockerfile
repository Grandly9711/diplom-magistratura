# This local base must first match the declared credential-free agent image ID.
# Only the public fixture binary changes; no permission/resource/credential field.
FROM aprime-jenkins-agent:20261109
COPY ci-probe /usr/local/bin/ci-probe
