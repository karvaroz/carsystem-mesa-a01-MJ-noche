# Frontend: compila la exportación estática de Next.js y la sirve con nginx,
# que reenvía /api al backend (mismo origen: cookies de sesión y CSRF sin CORS).
FROM node:24-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/out /usr/share/nginx/html
EXPOSE 80
