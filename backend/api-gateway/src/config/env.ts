import path from "node:path";
import dotenv from "dotenv";
import { gatewayEnvSchema, type GatewayEnv } from "../validators/env.validator";

// Load root .env if present; environment variables already set in the process take precedence.
dotenv.config({ path: path.resolve(process.cwd(), "../../.env") });
dotenv.config();

const parsedEnv = gatewayEnvSchema.safeParse(process.env);

if (!parsedEnv.success) {
  const formatted = parsedEnv.error.flatten().fieldErrors;
  throw new Error(`Invalid API Gateway environment configuration: ${JSON.stringify(formatted)}`);
}

export const env: GatewayEnv = parsedEnv.data;
