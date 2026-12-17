CREATE TABLE "public"."tandem_education_sessions" (
  "id" UUID NOT NULL,
  "organization_id" UUID NOT NULL,
  "teacher_id" UUID NOT NULL,
  "world_id" UUID NOT NULL,
  "release_id" UUID NOT NULL,
  "case_id" UUID,
  "status" TEXT NOT NULL CHECK ("status" IN ('reviewed','active','closed','cancelled')),
  "revision" INTEGER NOT NULL DEFAULT 0 CHECK ("revision" >= 0),
  "plan_hash" TEXT NOT NULL CHECK ("plan_hash" ~ '^[0-9a-f]{64}$'),
  "plan" JSONB NOT NULL,
  "state" JSONB NOT NULL,
  "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "updated_at" TIMESTAMPTZ(6) NOT NULL,
  CONSTRAINT "tandem_education_sessions_pkey" PRIMARY KEY ("id"),
  CONSTRAINT "tandem_education_sessions_organization_id_fkey" FOREIGN KEY ("organization_id") REFERENCES "public"."organizations"("id") ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT "tandem_education_sessions_teacher_id_fkey" FOREIGN KEY ("teacher_id") REFERENCES "public"."user_accounts"("id") ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT "tandem_education_sessions_case_id_fkey" FOREIGN KEY ("case_id") REFERENCES "public"."cases"("id") ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE UNIQUE INDEX "tandem_education_sessions_case_id_key" ON "public"."tandem_education_sessions"("case_id");
CREATE INDEX "tandem_education_sessions_organization_id_teacher_id_idx" ON "public"."tandem_education_sessions"("organization_id","teacher_id");
