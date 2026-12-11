import express, { type Express } from "express";
import { env } from "./config/env";
import { correlationIdMiddleware } from "./middleware/correlationId";
import { corsMiddleware } from "./middleware/cors";
import { errorHandler, notFoundHandler } from "./middleware/errorHandler";
import { rateLimitMiddleware } from "./middleware/rateLimit";
import { requestLoggerMiddleware } from "./middleware/requestLogger";
import { requestTimerMiddleware } from "./middleware/requestTimer";
import { securityHeadersMiddleware } from "./middleware/securityHeaders";
import { healthRouter } from "./routes/health.routes";
import { inventoryRouter } from "./routes/inventory.routes";
import { ordersRouter } from "./routes/orders.routes";
import { productsRouter } from "./routes/products.routes";
import { terminalsRouter } from "./routes/terminals.routes";

export function createApp(): Express {
  const app = express();

  if (env.NODE_ENV === "production") {
    app.set("trust proxy", 1);
  }
  app.disable("x-powered-by");
  app.use(securityHeadersMiddleware);
  app.use(corsMiddleware);
  app.use(express.json({ limit: "256kb" }));
  app.use(correlationIdMiddleware);
  app.use(requestTimerMiddleware);
  app.use(requestLoggerMiddleware);
  app.use(rateLimitMiddleware);

  app.use("/", healthRouter);
  app.use("/api/v1/products", productsRouter);
  app.use("/api/v1/inventory", inventoryRouter);
  app.use("/api/v1/orders", ordersRouter);
  app.use("/api/v1/terminals", terminalsRouter);

  app.use(notFoundHandler);
  app.use(errorHandler);

  return app;
}
