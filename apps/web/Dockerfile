# Versione pubblica dell'app (telefono): pagine già compilate servite da Caddy.
# In sviluppo sul PC si usa invece il servizio "web" di compose.yaml.
FROM node:22-slim AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /web/dist /srv
