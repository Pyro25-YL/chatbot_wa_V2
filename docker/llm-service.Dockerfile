FROM ollama/ollama@sha256:d7edb5650ebf7affccf385e66c64dd65c73bb4d49b8d56f9d1250f5873ffcc06 AS scripts
COPY --chmod=755 app/llm-service/init_model.sh docker/ollama-entrypoint.sh /scripts/
RUN sed -i 's/\r$//' /scripts/*.sh

FROM ollama/ollama@sha256:d7edb5650ebf7affccf385e66c64dd65c73bb4d49b8d56f9d1250f5873ffcc06
COPY --from=scripts /scripts/ /usr/local/bin/
RUN groupadd --gid 10001 ollama && useradd --uid 10001 --gid 10001 --create-home ollama \
    && install -d -o ollama -g ollama /var/lib/ollama
ENV HOME=/home/ollama OLLAMA_MODELS=/var/lib/ollama/models OLLAMA_HOST=0.0.0.0:11434 \
    OLLAMA_NO_CLOUD=true OLLAMA_NUM_PARALLEL=1
USER ollama
ENTRYPOINT ["/usr/local/bin/ollama-entrypoint.sh"]
