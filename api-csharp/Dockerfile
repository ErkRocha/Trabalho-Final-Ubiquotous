# Build multi-stage: SDK para compilar, runtime ASP.NET para rodar
FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
WORKDIR /src

# Cache do restore: só refaz se o .csproj mudar
COPY ApiCsharp.csproj ./
RUN dotnet restore

COPY . .
RUN dotnet publish -c Release -o /app --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:8.0
WORKDIR /app
COPY --from=build /app .
ENV PORT=8000
EXPOSE 8000
ENTRYPOINT ["dotnet", "ApiCsharp.dll"]
