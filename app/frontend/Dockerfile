FROM node:22-alpine
WORKDIR /site
ENV HOST=0.0.0.0 PORT=8510
COPY server.mjs .
COPY dist/ dist/
USER node
EXPOSE 8510
CMD ["node","server.mjs"]
