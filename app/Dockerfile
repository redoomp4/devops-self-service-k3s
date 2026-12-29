FROM mirror.gcr.io/library/nginx:1.27-alpine
RUN mkdir -p /config
COPY default.conf /etc/nginx/conf.d/default.conf
COPY index.html /config/index.html
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
EXPOSE 80
ENTRYPOINT ["/entrypoint.sh"]
