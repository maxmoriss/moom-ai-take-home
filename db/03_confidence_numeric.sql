DO $$
BEGIN
    IF (SELECT data_type FROM information_schema.columns
         WHERE table_name = 'document' AND column_name = 'confidence') = 'text' THEN
        ALTER TABLE document
            ALTER COLUMN confidence TYPE DOUBLE PRECISION
            USING CASE
                WHEN btrim(confidence) = '' THEN NULL
                WHEN btrim(confidence) LIKE '%\%' THEN
                    btrim(rtrim(btrim(confidence), '%'))::double precision / 100
                ELSE btrim(confidence)::double precision
            END;
        ALTER TABLE document
            ADD CONSTRAINT document_confidence_range
            CHECK (confidence >= 0 AND confidence <= 1);
    END IF;
END
$$;
