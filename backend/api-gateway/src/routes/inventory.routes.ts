import { Router } from "express";
import {
  adjustInventory,
  getInventory,
  listInventory,
  listInventoryMovements,
} from "../controllers/inventory.controller";
import { validateRequest } from "../middleware/validateRequest";
import {
  inventoryAdjustmentBodySchema,
  paginationQuerySchema,
  productIdParamSchema,
} from "../validators/gateway.validator";

export const inventoryRouter = Router();

inventoryRouter.get("/", validateRequest({ query: paginationQuerySchema }), (req, res, next) => {
  void listInventory(req, res).catch(next);
});

inventoryRouter.post(
  "/adjustments",
  validateRequest({ body: inventoryAdjustmentBodySchema }),
  (req, res, next) => {
    void adjustInventory(req, res).catch(next);
  },
);

inventoryRouter.get(
  "/:productId/movements",
  validateRequest({ params: productIdParamSchema, query: paginationQuerySchema }),
  (req, res, next) => {
    void listInventoryMovements(req, res).catch(next);
  },
);

inventoryRouter.get(
  "/:productId",
  validateRequest({ params: productIdParamSchema }),
  (req, res, next) => {
    void getInventory(req, res).catch(next);
  },
);
