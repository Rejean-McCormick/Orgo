-- Forward-only extension. Existing roles are unclassified at revision zero.
ALTER TABLE "public"."roles"
  ADD COLUMN "semantic_refs" JSONB,
  ADD COLUMN "semantic_revision" INTEGER NOT NULL DEFAULT 0;
