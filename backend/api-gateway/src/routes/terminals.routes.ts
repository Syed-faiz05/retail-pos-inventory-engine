import { Router } from "express";
import { createTerminal, listTerminals } from "../controllers/terminals.controller";
import { validateRequest } from "../middleware/validateRequest";
import { createTerminalBodySchema, paginationQuerySchema } from "../validators/gateway.validator";

export const terminalsRouter = Router();

terminalsRouter.get("/", validateRequest({ query: paginationQuerySchema }), (req, res, next) => {
  void listTerminals(req, res).catch(next);
});

terminalsRouter.post("/", validateRequest({ body: createTerminalBodySchema }), (req, res, next) => {
  void createTerminal(req, res).catch(next);
});
