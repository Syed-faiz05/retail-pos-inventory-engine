import { Router } from "express";
import {
  createProduct,
  getProduct,
  listProducts,
  updateProduct,
} from "../controllers/products.controller";
import { validateRequest } from "../middleware/validateRequest";
import {
  createProductBodySchema,
  paginationQuerySchema,
  productIdParamSchema,
  updateProductBodySchema,
} from "../validators/gateway.validator";

export const productsRouter = Router();

productsRouter.post("/", validateRequest({ body: createProductBodySchema }), (req, res, next) => {
  void createProduct(req, res).catch(next);
});

productsRouter.get("/", validateRequest({ query: paginationQuerySchema }), (req, res, next) => {
  void listProducts(req, res).catch(next);
});

productsRouter.get(
  "/:productId",
  validateRequest({ params: productIdParamSchema }),
  (req, res, next) => {
    void getProduct(req, res).catch(next);
  },
);

productsRouter.patch(
  "/:productId",
  validateRequest({ params: productIdParamSchema, body: updateProductBodySchema }),
  (req, res, next) => {
    void updateProduct(req, res).catch(next);
  },
);
