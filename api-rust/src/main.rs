use std::{env, time::Duration};

use axum::{
    extract::{rejection::JsonRejection, Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::get,
    Json, Router,
};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use sqlx::{
    postgres::{PgConnectOptions, PgPoolOptions},
    FromRow, PgPool,
};

#[derive(Deserialize)]
struct UserInput {
    name: Option<String>,
    email: Option<String>,
    user: Option<String>,
    password: Option<String>,
}

struct ValidUser {
    name: String,
    email: String,
    username: String,
    password_hash: String,
}

#[derive(Serialize, FromRow)]
struct UserOut {
    id: i32,
    name: String,
    email: String,
    #[serde(rename = "user")]
    username: String,
}

enum ApiError {
    BadRequest(&'static str),
    NotFound,
    Internal,
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        match self {
            ApiError::BadRequest(msg) => {
                (StatusCode::BAD_REQUEST, Json(serde_json::json!({ "error": msg }))).into_response()
            }
            ApiError::NotFound => (
                StatusCode::NOT_FOUND,
                Json(serde_json::json!({ "error": "usuário não encontrado" })),
            )
                .into_response(),
            ApiError::Internal => StatusCode::INTERNAL_SERVER_ERROR.into_response(),
        }
    }
}

impl From<sqlx::Error> for ApiError {
    fn from(e: sqlx::Error) -> Self {
        eprintln!("erro no banco: {e}");
        ApiError::Internal
    }
}

fn hash_password(password: &str) -> String {
    hex::encode(Sha256::digest(password.as_bytes()))
}

fn validate(body: Result<Json<UserInput>, JsonRejection>) -> Result<ValidUser, ApiError> {
    let Json(input) = body.map_err(|_| ApiError::BadRequest("JSON inválido"))?;
    let field = |v: Option<String>| v.map(|s| s.trim().to_owned()).filter(|s| !s.is_empty());

    let (Some(name), Some(email), Some(username), Some(password)) = (
        field(input.name),
        field(input.email),
        field(input.user),
        input.password.filter(|p| !p.is_empty()),
    ) else {
        return Err(ApiError::BadRequest("name, email, user e password são obrigatórios"));
    };
    if !email.contains('@') {
        return Err(ApiError::BadRequest("email inválido"));
    }
    Ok(ValidUser { name, email, username, password_hash: hash_password(&password) })
}

fn parse_id(raw: &str) -> Result<i32, ApiError> {
    raw.parse().map_err(|_| ApiError::NotFound)
}

async fn create_user(
    State(db): State<PgPool>,
    body: Result<Json<UserInput>, JsonRejection>,
) -> Result<(StatusCode, Json<UserOut>), ApiError> {
    let u = validate(body)?;
    let created = sqlx::query_as::<_, UserOut>(
        "INSERT INTO users (name, email, username, password) VALUES ($1, $2, $3, $4)
         RETURNING id, name, email, username",
    )
    .bind(u.name)
    .bind(u.email)
    .bind(u.username)
    .bind(u.password_hash)
    .fetch_one(&db)
    .await?;
    Ok((StatusCode::CREATED, Json(created)))
}

async fn list_users(State(db): State<PgPool>) -> Result<Json<Vec<UserOut>>, ApiError> {
    let users = sqlx::query_as::<_, UserOut>("SELECT id, name, email, username FROM users ORDER BY id")
        .fetch_all(&db)
        .await?;
    Ok(Json(users))
}

async fn get_user(State(db): State<PgPool>, Path(id): Path<String>) -> Result<Json<UserOut>, ApiError> {
    let id = parse_id(&id)?;
    sqlx::query_as::<_, UserOut>("SELECT id, name, email, username FROM users WHERE id = $1")
        .bind(id)
        .fetch_optional(&db)
        .await?
        .map(Json)
        .ok_or(ApiError::NotFound)
}

async fn update_user(
    State(db): State<PgPool>,
    Path(id): Path<String>,
    body: Result<Json<UserInput>, JsonRejection>,
) -> Result<Json<UserOut>, ApiError> {
    let id = parse_id(&id)?;
    let u = validate(body)?;
    sqlx::query_as::<_, UserOut>(
        "UPDATE users SET name = $1, email = $2, username = $3, password = $4 WHERE id = $5
         RETURNING id, name, email, username",
    )
    .bind(u.name)
    .bind(u.email)
    .bind(u.username)
    .bind(u.password_hash)
    .bind(id)
    .fetch_optional(&db)
    .await?
    .map(Json)
    .ok_or(ApiError::NotFound)
}

async fn delete_user(State(db): State<PgPool>, Path(id): Path<String>) -> Result<StatusCode, ApiError> {
    let id = parse_id(&id)?;
    let result = sqlx::query("DELETE FROM users WHERE id = $1").bind(id).execute(&db).await?;
    if result.rows_affected() == 0 {
        Err(ApiError::NotFound)
    } else {
        Ok(StatusCode::NO_CONTENT)
    }
}

fn env_or(key: &str, default: &str) -> String {
    env::var(key).unwrap_or_else(|_| default.to_owned())
}


async fn connect_and_migrate() -> PgPool {
    let schema = env_or("DB_SCHEMA", "api_rust");
    let pool_size: u32 = env_or("DB_POOL_SIZE", "20").parse().expect("DB_POOL_SIZE inválido");

    let options = PgConnectOptions::new()
        .host(&env_or("DB_HOST", "localhost"))
        .port(env_or("DB_PORT", "5432").parse().expect("DB_PORT inválido"))
        .database(&env_or("DB_NAME", "usersdb"))
        .username(&env_or("DB_USER", "postgres"))
        .password(&env_or("DB_PASSWORD", ""))
        // cada conexão já nasce apontando para o schema desta API
        .options([("search_path", schema.as_str())]);

    for attempt in 1..=30 {
        let result = async {
            let pool = PgPoolOptions::new()
                .max_connections(pool_size)
                .acquire_timeout(Duration::from_secs(10))
                .connect_with(options.clone())
                .await?;
            sqlx::query(
                "CREATE TABLE IF NOT EXISTS users (
                    id       SERIAL PRIMARY KEY,
                    name     TEXT NOT NULL,
                    email    TEXT NOT NULL,
                    username TEXT NOT NULL,
                    password TEXT NOT NULL
                )",
            )
            .execute(&pool)
            .await?;
            Ok::<_, sqlx::Error>(pool)
        }
        .await;

        match result {
            Ok(pool) => {
                println!("conectado ao Postgres (schema {schema}, pool {pool_size})");
                return pool;
            }
            Err(e) => {
                eprintln!("tentativa {attempt}/30 de conectar falhou: {e}");
                tokio::time::sleep(Duration::from_secs(2)).await;
            }
        }
    }
    panic!("não foi possível conectar ao Postgres");
}

async fn shutdown_signal() {
    let ctrl_c = async { tokio::signal::ctrl_c().await.ok() };
    #[cfg(unix)]
    let term = async {
        tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
            .expect("falha ao registrar SIGTERM")
            .recv()
            .await
    };
    #[cfg(not(unix))]
    let term = std::future::pending::<()>();
    tokio::select! { _ = ctrl_c => {}, _ = term => {} }
}

#[tokio::main]
async fn main() {
    let db = connect_and_migrate().await;

    let app = Router::new()
        .route("/users", get(list_users).post(create_user))
        .route("/users/:id", get(get_user).put(update_user).delete(delete_user))
        .with_state(db);

    let addr = format!("0.0.0.0:{}", env_or("PORT", "8000"));
    let listener = tokio::net::TcpListener::bind(&addr).await.expect("falha ao abrir a porta");
    println!("api-rust ouvindo em {addr}");
    axum::serve(listener, app)
        .with_graceful_shutdown(shutdown_signal())
        .await
        .expect("erro no servidor");
}
