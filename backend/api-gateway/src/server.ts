import { createApp } from "./app";
import { env } from "./config/env";

const app = createApp();
const port = env.PORT ?? env.GATEWAY_PORT;

const server = app.listen(port, () => {
  console.info(
    JSON.stringify({
      level: "info",
      service: "api-gateway",
      message: `API Gateway listening on port ${port}`,
      environment: env.NODE_ENV,
      transactionEngineUrl: env.TRANSACTION_ENGINE_URL,
    }),
  );
});

server.keepAliveTimeout = 65_000;
server.headersTimeout = 66_000;

function shutdown(signal: string): void {
  console.info(
    JSON.stringify({
      level: "info",
      service: "api-gateway",
      message: `Received ${signal}, shutting down`,
    }),
  );
  server.close(() => {
    process.exit(0);
  });
}

process.on("SIGINT", () => shutdown("SIGINT"));
process.on("SIGTERM", () => shutdown("SIGTERM"));
