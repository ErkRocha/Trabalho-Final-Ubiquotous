# Build multi-stage: compila em release e copia só o binário para uma imagem enxuta
FROM rust:1-slim-bookworm AS build
WORKDIR /app

# Cache das dependências: compila um main vazio antes de copiar o código
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo "fn main() {}" > src/main.rs \
    && cargo build --release \
    && rm -rf src

COPY src ./src
RUN touch src/main.rs && cargo build --release

FROM debian:bookworm-slim
COPY --from=build /app/target/release/api-rust /usr/local/bin/api-rust
ENV PORT=8000
EXPOSE 8000
CMD ["api-rust"]
