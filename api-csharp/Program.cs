using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Npgsql;

static string Env(string key, string fallback) =>
    Environment.GetEnvironmentVariable(key) is { Length: > 0 } v ? v : fallback;

var schema = Env("DB_SCHEMA", "api_csharp");
var poolSize = int.Parse(Env("DB_POOL_SIZE", "20"));

var connectionString = new NpgsqlConnectionStringBuilder
{
    Host = Env("DB_HOST", "localhost"),
    Port = int.Parse(Env("DB_PORT", "5432")),
    Database = Env("DB_NAME", "usersdb"),
    Username = Env("DB_USER", "postgres"),
    Password = Env("DB_PASSWORD", ""),
    SearchPath = schema,
    MaxPoolSize = poolSize,
}.ConnectionString;

var builder = WebApplication.CreateSlimBuilder(args);
builder.WebHost.UseUrls($"http://0.0.0.0:{Env("PORT", "8000")}");

builder.Services.AddDbContextPool<AppDb>(o => o.UseNpgsql(connectionString), poolSize);

var app = builder.Build();

await CreateTableAsync(app.Services, schema, poolSize);

var users = app.MapGroup("/users");

users.MapGet("/", async (AppDb db) =>
    Results.Ok(await db.Users.AsNoTracking()
        .OrderBy(u => u.Id)
        .Select(u => new UserOut(u.Id, u.Name, u.Email, u.Username))
        .ToListAsync()));

users.MapGet("/{id:int}", async (int id, AppDb db) =>
    await db.Users.AsNoTracking()
        .Where(u => u.Id == id)
        .Select(u => new UserOut(u.Id, u.Name, u.Email, u.Username))
        .FirstOrDefaultAsync() is { } user
        ? Results.Ok(user)
        : NotFound());

users.MapPost("/", async (HttpRequest req, AppDb db) =>
{
    var (input, error) = await Validation.ReadAsync(req);
    if (error is not null) return error;

    var user = new User
    {
        Name = input!.Name,
        Email = input.Email,
        Username = input.User,
        Password = Validation.HashPassword(input.Password),
    };
    db.Users.Add(user);
    await db.SaveChangesAsync();
    return Results.Created($"/users/{user.Id}", UserOut.From(user));
});

users.MapPut("/{id:int}", async (int id, HttpRequest req, AppDb db) =>
{
    var (input, error) = await Validation.ReadAsync(req);
    if (error is not null) return error;

    var user = await db.Users.FindAsync(id);
    if (user is null) return NotFound();

    user.Name = input!.Name;
    user.Email = input.Email;
    user.Username = input.User;
    user.Password = Validation.HashPassword(input.Password);
    await db.SaveChangesAsync();
    return Results.Ok(UserOut.From(user));
});

users.MapDelete("/{id:int}", async (int id, AppDb db) =>
    await db.Users.Where(u => u.Id == id).ExecuteDeleteAsync() > 0
        ? Results.NoContent()
        : NotFound());

app.Run();

static IResult NotFound() => Results.NotFound(new { error = "usuário não encontrado" });

static async Task CreateTableAsync(IServiceProvider services, string schema, int poolSize)
{
    for (var attempt = 1; attempt <= 30; attempt++)
    {
        try
        {
            using var scope = services.CreateScope();
            var db = scope.ServiceProvider.GetRequiredService<AppDb>();
            await db.Database.ExecuteSqlRawAsync("""
                CREATE TABLE IF NOT EXISTS users (
                    id       SERIAL PRIMARY KEY,
                    name     TEXT NOT NULL,
                    email    TEXT NOT NULL,
                    username TEXT NOT NULL,
                    password TEXT NOT NULL
                )
                """);
            Console.WriteLine($"conectado ao Postgres (schema {schema}, pool {poolSize})");
            return;
        }
        catch (Exception e) when (e is NpgsqlException or InvalidOperationException)
        {
            Console.Error.WriteLine($"tentativa {attempt}/30 de conectar falhou: {e.Message}");
            await Task.Delay(TimeSpan.FromSeconds(2));
        }
    }
    throw new Exception("não foi possível conectar ao Postgres");
}



class User
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Email { get; set; } = "";
    public string Username { get; set; } = ""; 
    public string Password { get; set; } = "";
}


record UserOut(int Id, string Name, string Email, string User)
{
    public static UserOut From(User u) => new(u.Id, u.Name, u.Email, u.Username);
}

record UserInput(string? Name, string? Email, string? User, string? Password);

record ValidInput(string Name, string Email, string User, string Password);

class AppDb(DbContextOptions<AppDb> options) : DbContext(options)
{
    public DbSet<User> Users => Set<User>();

    protected override void OnModelCreating(ModelBuilder model)
    {

        model.Entity<User>(e =>
        {
            e.ToTable("users");
            e.Property(u => u.Id).HasColumnName("id");
            e.Property(u => u.Name).HasColumnName("name");
            e.Property(u => u.Email).HasColumnName("email");
            e.Property(u => u.Username).HasColumnName("username");
            e.Property(u => u.Password).HasColumnName("password");
        });
    }
}


static class Validation
{
    static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public static string HashPassword(string password) =>
        Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(password))).ToLowerInvariant();

    public static async Task<(ValidInput?, IResult?)> ReadAsync(HttpRequest req)
    {
        if (!req.HasJsonContentType())
            return (null, Bad("JSON inválido"));

        UserInput? input;
        try
        {
            input = await JsonSerializer.DeserializeAsync<UserInput>(req.Body, Json);
        }
        catch (JsonException)
        {
            return (null, Bad("JSON inválido"));
        }

        var name = input?.Name?.Trim();
        var email = input?.Email?.Trim();
        var user = input?.User?.Trim();
        var password = input?.Password;

        if (string.IsNullOrEmpty(name) || string.IsNullOrEmpty(email) ||
            string.IsNullOrEmpty(user) || string.IsNullOrEmpty(password))
            return (null, Bad("name, email, user e password são obrigatórios"));
        if (!email.Contains('@'))
            return (null, Bad("email inválido"));

        return (new ValidInput(name, email, user, password), null);
    }

    static IResult Bad(string msg) => Results.BadRequest(new { error = msg });
}
