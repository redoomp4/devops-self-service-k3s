FROM mirror.gcr.io/library/node:18-alpine AS builder
WORKDIR /app
COPY package.json yarn.lock ./
RUN yarn install --frozen-lockfile --network-timeout 120000 || yarn install --network-timeout 120000
COPY . .
ENV PUBLIC_URL=/
ENV CI=false
ENV NODE_OPTIONS=--openssl-legacy-provider
RUN yarn build

FROM mirror.gcr.io/library/nginx:1.27-alpine
COPY --from=builder /app/build /usr/share/nginx/html
COPY default.conf /etc/nginx/conf.d/default.conf
RUN printf "ok" > /usr/share/nginx/html/healthz
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
