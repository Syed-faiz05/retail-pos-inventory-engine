import { Router } from "express";
import { getGatewayHealth, getSystemHealth } from "../controllers/health.controller";

export const healthRouter = Router();

healthRouter.get("/health", getGatewayHealth);
healthRouter.get("/health/dependencies", (req, res, next) => {
  void getSystemHealth(req, res).catch(next);
});
