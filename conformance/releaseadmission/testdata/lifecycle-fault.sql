-- Private stand only. Abort the second half of a cross-system transition.
-- The normal command and both gateways are unchanged during fault injection.
CREATE TABLE public.fixture_lifecycle_fault(phase text PRIMARY KEY);
INSERT INTO public.fixture_lifecycle_fault VALUES ('pinned'),('released');
CREATE FUNCTION public.fixture_fail_lifecycle_ack() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
    IF NEW.phase<>OLD.phase AND EXISTS(SELECT FROM public.fixture_lifecycle_fault WHERE phase=NEW.phase) THEN
        RAISE LOG 'fixture lifecycle acknowledgement refused: %',NEW.phase;
        RAISE EXCEPTION 'fixture lifecycle acknowledgement refused' USING ERRCODE='40001';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER fixture_fail_lifecycle_ack BEFORE UPDATE ON pipeline_admission.secureworkload_lifecycles
    FOR EACH ROW EXECUTE FUNCTION public.fixture_fail_lifecycle_ack();
