-- Busca do catalogo sem acento e ordenacao alfabetica natural.
--
-- idx_projects_description_trgm e removido: sua expressao
-- COALESCE(local_short_description, source_summary) nao casa com a query
-- (COALESCE(..., '') por coluna) e a busca nova e um OR com EXISTS, entao o
-- indice nunca era usado. idx_projects_title_trgm permanece para as buscas
-- por titulo do admin e de "Meus projetos" (p.title ILIKE, sem f_unaccent).
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE OR REPLACE FUNCTION public.f_unaccent(text) RETURNS text
  LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
  AS $$ SELECT public.unaccent('public.unaccent'::regdictionary, $1) $$;

CREATE COLLATION IF NOT EXISTS public.natural_sort (provider = icu, locale = 'pt-BR-u-kn-true');

DROP INDEX IF EXISTS idx_projects_description_trgm;
