import { Router } from "express";
import { createOrder, getOrder, listOrders } from "../controllers/orders.controller";
import { validateRequest } from "../middleware/validateRequest";
import {
  createOrderBodySchema,
  orderIdParamSchema,
  paginationQuerySchema,
} from "../validators/gateway.validator";

export const ordersRouter = Router();

ordersRouter.post("/", validateRequest({ body: createOrderBodySchema }), (req, res, next) => {
  void createOrder(req, res).catch(next);
});

ordersRouter.get("/", validateRequest({ query: paginationQuerySchema }), (req, res, next) => {
  void listOrders(req, res).catch(next);
});

ordersRouter.get("/:orderId", validateRequest({ params: orderIdParamSchema }), (req, res, next) => {
  void getOrder(req, res).catch(next);
});
