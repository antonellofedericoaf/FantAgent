-- Preserve the existing internal admin role; distinguish the platform owner explicitly.
ALTER TABLE saas_users ADD COLUMN IF NOT EXISTS is_superuser BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE saas_users ADD CONSTRAINT saas_superuser_requires_admin CHECK(NOT is_superuser OR role='admin');
CREATE UNIQUE INDEX saas_one_platform_superuser ON saas_users(is_superuser) WHERE is_superuser;
