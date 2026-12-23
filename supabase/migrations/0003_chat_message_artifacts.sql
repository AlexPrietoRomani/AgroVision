-- ============================================================================
-- Archivo: 0003_chat_message_artifacts.sql
-- Descripción:
-- Añade a `public.chat_messages` la columna `artifacts` (gráficas, tablas y mapas
-- que acompañan una respuesta del asistente). Ver docs/db/diseno_db.md §3.6.
--
-- Idempotencia: ADD COLUMN IF NOT EXISTS. Las filas previas quedan con '[]'.
-- ============================================================================

BEGIN;

ALTER TABLE public.chat_messages
    ADD COLUMN IF NOT EXISTS artifacts JSONB NOT NULL DEFAULT '[]'::JSONB;

COMMIT;

-- ============================================================================
-- Reversa (down) — ejecutar manualmente solo para deshacer esta migración.
-- ============================================================================
-- BEGIN;
-- ALTER TABLE public.chat_messages DROP COLUMN IF EXISTS artifacts;
-- COMMIT;
