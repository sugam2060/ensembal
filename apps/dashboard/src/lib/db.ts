import { Pool } from "pg";

/** The "dashboard" login: Better Auth's tables, and queuing email. */
export const pool = new Pool({ connectionString: process.env.DATABASE_URL });
