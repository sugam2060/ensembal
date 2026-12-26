FROM node:24-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1

COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# The build imports the login setup, which refuses to load without a secret. This one is
# random, used only here and not kept; the real one is given at start.
RUN BETTER_AUTH_SECRET="$(node -e "process.stdout.write(require('crypto').randomBytes(32).toString('hex'))")" npm run build

# A named volume mounted here takes this ownership.
RUN mkdir /secrets && chown node:node /secrets && chown -R node:node /app/.next
USER node
EXPOSE 3000
CMD ["sh", "docker-start.sh"]
