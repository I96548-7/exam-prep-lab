from django.db import migrations

FORWARD_SQL = """
CREATE OR REPLACE FUNCTION check_question_options() RETURNS trigger AS $$
DECLARE
    qids bigint[];
    qid bigint;
    option_count integer;
    correct_count integer;
BEGIN
    IF TG_OP = 'DELETE' THEN
        qids := ARRAY[OLD.question_id];
    ELSIF TG_OP = 'UPDATE' THEN
        qids := ARRAY[NEW.question_id];
        IF OLD.question_id IS DISTINCT FROM NEW.question_id THEN
            qids := qids || OLD.question_id;
        END IF;
    ELSE
        qids := ARRAY[NEW.question_id];
    END IF;
    FOREACH qid IN ARRAY qids LOOP
        IF NOT EXISTS (SELECT 1 FROM core_question WHERE id = qid) THEN
            CONTINUE;
        END IF;
        SELECT count(*), count(*) FILTER (WHERE is_correct)
          INTO option_count, correct_count
          FROM core_answeroption
         WHERE question_id = qid;
        IF option_count < 2 OR option_count > 6 OR correct_count <> 1 THEN
            RAISE EXCEPTION 'question % must have between 2 and 6 options and exactly one correct option (options=%, correct=%)',
                qid, option_count, correct_count;
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER question_options_valid
AFTER INSERT OR UPDATE OR DELETE ON core_answeroption
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_question_options();

CREATE OR REPLACE FUNCTION check_attempt_immutable() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'completed' THEN
        IF NEW.status IS DISTINCT FROM OLD.status
           OR NEW.score IS DISTINCT FROM OLD.score
           OR NEW.total IS DISTINCT FROM OLD.total
           OR NEW.completed_at IS DISTINCT FROM OLD.completed_at
           OR NEW.topic_title IS DISTINCT FROM OLD.topic_title
           OR NEW.started_at IS DISTINCT FROM OLD.started_at THEN
            RAISE EXCEPTION 'completed attempt % is immutable', OLD.id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER attempt_snapshot_immutable
BEFORE UPDATE ON core_attempt
FOR EACH ROW EXECUTE FUNCTION check_attempt_immutable();

CREATE OR REPLACE FUNCTION check_attempt_question_immutable() RETURNS trigger AS $$
DECLARE
    attempt_status varchar;
BEGIN
    SELECT status INTO attempt_status FROM core_attempt WHERE id = OLD.attempt_id;
    IF attempt_status = 'completed' THEN
        IF NEW.attempt_id IS DISTINCT FROM OLD.attempt_id
           OR NEW.position IS DISTINCT FROM OLD.position
           OR NEW.question_text IS DISTINCT FROM OLD.question_text
           OR NEW.options IS DISTINCT FROM OLD.options
           OR NEW.correct_index IS DISTINCT FROM OLD.correct_index
           OR NEW.selected_index IS DISTINCT FROM OLD.selected_index THEN
            RAISE EXCEPTION 'attempt question % of completed attempt is immutable', OLD.id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER attempt_snapshot_immutable
BEFORE UPDATE ON core_attemptquestion
FOR EACH ROW EXECUTE FUNCTION check_attempt_question_immutable();
"""

REVERSE_SQL = """
DROP TRIGGER IF EXISTS attempt_snapshot_immutable ON core_attemptquestion;
DROP FUNCTION IF EXISTS check_attempt_question_immutable();
DROP TRIGGER IF EXISTS attempt_snapshot_immutable ON core_attempt;
DROP FUNCTION IF EXISTS check_attempt_immutable();
DROP TRIGGER IF EXISTS question_options_valid ON core_answeroption;
DROP FUNCTION IF EXISTS check_question_options();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
