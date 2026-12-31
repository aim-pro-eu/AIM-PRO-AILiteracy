"""#161, D45: a learner's question asked from an activity whose intent differs from the role's.

The activity the learner asks from is the question's context, not the task of the step: the coach
(``SOCRATIC_GUIDANCE``) and the Teacher (``EXPLAIN``) are planned on a ``PRACTICE`` or an ``ASSESS``
activity, through D39's direct plan and through the Lead, and their plan goes through
``authorize_plan`` as a real one does. An activity the Lead associates on its own initiative must
still have the step's intent. Synthetic data only; no model call.
"""

import json
import logging
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from agent_system.config import OrchestratorSettings, parse_agent_file
from agent_system.dispatch import TaskDispatcher
from agent_system.orchestrator import Orchestrator
from agent_system.plan import PlanStep
from learning.context import LearningRequest, RunContext
from learning.metamodel import load_contract
from learning.outputs import LearningResponse, SemanticReview, WorkerOutput
from learning.planning import LearningPlanDraft, LearningStepDraft, authorize_plan, direct_plan
from tests.learning_fixtures import record, ref
from tests.test_learning_context import policy
from tests.test_learning_profiles import registry, specialization
from tests.test_learning_validation import snapshot


OUTCOME = record("LearningOutcome", "outcome", {"statement": "Apply the method", "topics": [ref("Topic", "topic")]})
ROLES = {"SOCRATIC_GUIDANCE": ("SOCRATIC", "socratic", "SOCRATIC_TURN"),
         "EXPLAIN": ("TEACHER", "teacher", "EXPLANATION")}


def activity(intent):
    return record("ActivityDefinition", intent.lower() + "-activity", {
        "instruction": "Synthetic " + intent.lower() + " activity", "intent": intent,
        "format": "SHORT_STRUCTURED" if intent == "PRACTICE" else "CASE_ANALYSIS",
        "outcomes": [OUTCOME.ref.model_dump()]})


def question(intent, asked_from, *profiles):
    snap = snapshot(*profiles, OUTCOME, asked_from)
    root = snap.context.model_copy(update={"fields": {**snap.context.fields, "mode": "LEARNING"}})
    request = LearningRequest(request_id="question", context_ref=root.ref, subject_key="learner",
                              text="How do I start?", intent=intent, problem_key=asked_from.id,
                              activity_refs=(asked_from.ref,))
    return RunContext(replace(snap, context=root), policy(), load_contract(), request,
                      snap.get(ref("Participant", "learner")), profiles)


def lead_step(intent, profile, activities):
    role, name, output = ROLES[intent]
    return LearningStepDraft(step=PlanStep(id="answer", agent=name, task="Answer the learner"),
                             specialization=profile.ref, intent=intent, expected_output=output,
                             activities=tuple(a.ref for a in activities), coverage=(OUTCOME.ref,))


class QuestionContextTest(unittest.TestCase):
    def test_coach_and_teacher_are_planned_from_practice_and_assess_activities(self):
        for intent, (role, name, output) in ROLES.items():
            for asked_intent in ("PRACTICE", "ASSESS"):
                with self.subTest(help=role, activity=asked_intent):
                    asked_from = activity(asked_intent)
                    profile = specialization(role, name)
                    context = question(intent, asked_from, profile)
                    workers = registry(name)
                    [direct] = direct_plan(context, workers) or (None,)
                    self.assertIsNotNone(direct, "the D39 direct plan gives up")
                    self.assertEqual((direct.step.agent, direct.expected_output, direct.coverage),
                                     (name, output, (OUTCOME.ref,)))
                    self.assertEqual(direct.record.fields["activities"], [asked_from.ref.model_dump()])
                    self.assertEqual(direct.record.fields["intent"], intent)
                    [led] = authorize_plan(LearningPlanDraft(steps=(lead_step(intent, profile, (asked_from,)),)),
                                           context, workers)
                    self.assertEqual(led.record.fields["activities"], [asked_from.ref.model_dump()])
                    with self.assertRaisesRegex(ValueError, "Plan omits a requested activity"):
                        authorize_plan(LearningPlanDraft(steps=(lead_step(intent, profile, ()),)), context, workers)

    def test_an_activity_the_learner_did_not_ask_from_keeps_the_intent_rule(self):
        asked_from, other = activity("PRACTICE"), activity("ASSESS")
        profile = specialization("TEACHER", "teacher")
        context = question("EXPLAIN", asked_from, profile)
        context = replace(context, snapshot=snapshot(profile, OUTCOME, asked_from, other))
        context = replace(context, snapshot=replace(context.snapshot, context=context.snapshot.context.model_copy(
            update={"fields": {**context.snapshot.context.fields, "mode": "LEARNING"}})))
        with self.assertRaisesRegex(ValueError, "Activity intent does not match task"):
            authorize_plan(LearningPlanDraft(steps=(lead_step("EXPLAIN", profile, (asked_from, other)),)),
                           context, registry("teacher"))

    def test_the_lead_plans_the_coach_and_the_teacher_on_an_assessed_activity(self):
        for intent, (role, name, output) in ROLES.items():
            with self.subTest(help=role):
                asked_from = activity("ASSESS")
                # Two specializations of the role: the plan is not determined, so the Lead is asked (D39).
                profiles = (specialization(role, name),
                            specialization(role, name).model_copy(update={"id": "another-" + name}))
                context = question(intent, asked_from, *profiles)
                calls, briefs = [], []

                class Lead:
                    def kickoff(self, prompt, response_format=None):
                        calls.append(prompt)
                        if response_format is LearningPlanDraft:
                            value = LearningPlanDraft(steps=(lead_step(intent, profiles[0], (asked_from,)),))
                        elif response_format is SemanticReview:
                            value = SemanticReview(verdict="ACCEPT", reason="Checked")
                        else:
                            value = LearningResponse(kind="ANSWER", content="A synthetic answer")
                        return SimpleNamespace(pydantic=value)

                def worker(config, brief):
                    briefs.append(json.loads(brief.split("\nTASK_DATA\n")[1]))
                    return WorkerOutput(kind=output, content="A synthetic reply", coverage=(OUTCOME.ref,))

                workers = registry(name)
                orchestrator = Orchestrator(lead_llm="llm", registry=workers,
                    dispatcher=TaskDispatcher(registry=workers, worker=worker, logger=logging.getLogger("test")),
                    search=lambda *a, **k: {"documents": []}, settings=OrchestratorSettings(max_steps=6),
                    logger=logging.getLogger("test"), agent_factory=lambda **k: Lead(),
                    lead_config=parse_agent_file(Path(__file__).resolve().parents[1] / "control/lead.md"),
                    lead_skills=[])
                response = orchestrator.run(context.request, context=context)
                self.assertNotEqual(response.kind, "FAILURE", response.content)
                self.assertEqual(len(briefs), 1)
                self.assertEqual([a["ref"] for a in briefs[0]["activities_and_evidence"]], [asked_from.ref.model_dump()])
                instruction = calls[0].split("\nCONTRACT\n", 1)[0]
                self.assertIn("the question's context", instruction)


class RefusedPlanTest(unittest.TestCase):
    """#162: a plan refused by a plan rule is recorded with the rule; another failure may pass on a retry."""

    def run_with(self, lead_answer):
        asked_from = activity("ASSESS")
        profiles = (specialization("TEACHER", "teacher"),
                    specialization("TEACHER", "teacher").model_copy(update={"id": "another-teacher"}))
        context = question("EXPLAIN", asked_from, *profiles)

        class Lead:
            def kickoff(self, prompt, response_format=None):
                return SimpleNamespace(pydantic=lead_answer(profiles[0]))

        workers = registry("teacher")
        orchestrator = Orchestrator(lead_llm="llm", registry=workers,
            dispatcher=TaskDispatcher(registry=workers, worker=lambda *a: self.fail("No worker may run"),
                                      logger=logging.getLogger("test")),
            search=lambda *a, **k: self.fail("No retrieval may run"), settings=OrchestratorSettings(max_steps=6),
            logger=logging.getLogger("test"), agent_factory=lambda **k: Lead(),
            lead_config=parse_agent_file(Path(__file__).resolve().parents[1] / "control/lead.md"), lead_skills=[])
        return orchestrator.run(context.request, context=context)

    def test_a_refused_plan_records_its_rule_and_the_job_says_it(self):
        from learning.learner import Answer
        from services.jobs.learner import Asked, outcome
        response = self.run_with(lambda profile: LearningPlanDraft(steps=(lead_step("EXPLAIN", profile, ()),)))
        self.assertEqual(response.kind, "FAILURE")
        self.assertEqual([(f.code, f.reason) for f in response.findings],
                         [("PLAN_REFUSED", "Plan omits a requested activity")])
        # The learner reads the reason in their recorded answer; the operator in the job's detail.
        answer = Answer.model_validate({k: v for k, v in response.model_dump().items() if k in Answer.model_fields})
        self.assertEqual(answer.findings[0].code, "PLAN_REFUSED")
        self.assertEqual(outcome(Asked(response, True)), ("FAILED", (), "Plan refused: Plan omits a requested activity"))

    def test_another_failure_is_not_a_refusal(self):
        from services.jobs.learner import Asked, outcome
        def unavailable(profile):
            raise RuntimeError("provider unavailable")
        response = self.run_with(unavailable)
        self.assertEqual((response.kind, response.findings), ("FAILURE", ()))
        self.assertEqual(outcome(Asked(response, True)), ("FAILED", (), None))


if __name__ == "__main__":
    unittest.main()
