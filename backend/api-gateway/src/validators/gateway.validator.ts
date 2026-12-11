import { z } from "zod";

const uuidSchema = z.string().uuid("Must be a valid UUID");

export const productIdParamSchema = z.object({
  productId: uuidSchema,
});

export const orderIdParamSchema = z.object({
  orderId: uuidSchema,
});

export const paginationQuerySchema = z
  .object({
    limit: z.coerce.number().int().min(1).max(100).optional(),
    offset: z.coerce.number().int().min(0).optional(),
  })
  .passthrough();

export const createProductBodySchema = z
  .object({
    sku: z.string().trim().min(1).max(64),
    name: z.string().trim().min(1).max(150),
    unit_price: z.union([z.string().trim().min(1), z.number()]),
    is_active: z.boolean().optional(),
  })
  .strict();

export const updateProductBodySchema = z
  .object({
    name: z.string().trim().min(1).max(150).optional(),
    unit_price: z.union([z.string().trim().min(1), z.number()]).optional(),
    is_active: z.boolean().optional(),
  })
  .strict()
  .refine(
    (data) =>
      data.name !== undefined || data.unit_price !== undefined || data.is_active !== undefined,
    { message: "At least one updatable field (name, unit_price, is_active) must be provided." },
  );

export const inventoryAdjustmentBodySchema = z
  .object({
    product_id: uuidSchema,
    delta_quantity: z
      .number()
      .int()
      .refine((n) => n !== 0, "delta_quantity must be non-zero"),
    reason: z.string().trim().min(3).max(255),
    movement_type: z.enum(["RESTOCK", "ADJUSTMENT", "INITIAL_SEED"]).optional(),
    terminal_id: uuidSchema.optional(),
    terminal_code: z.string().trim().min(1).max(32).optional(),
  })
  .strict();

const orderItemSchema = z.object({
  product_id: uuidSchema,
  quantity: z.number().int().positive("quantity must be greater than 0"),
});

export const createOrderBodySchema = z
  .object({
    terminal_id: uuidSchema.optional(),
    terminal_code: z.string().trim().min(1).max(32).optional(),
    idempotency_key: z.string().trim().min(1).max(128).optional(),
    items: z.array(orderItemSchema).min(1, "Order must include at least one item"),
  })
  .refine((data) => (data.terminal_id !== undefined) !== (data.terminal_code !== undefined), {
    message: "Provide either terminal_id or terminal_code, not both.",
  });

export const createTerminalBodySchema = z
  .object({
    terminal_code: z.string().trim().min(1).max(32),
    name: z.string().trim().min(1).max(100),
    is_active: z.boolean().optional(),
  })
  .strict();
