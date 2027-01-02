"""Module ``teacher-syllabus``: the teacher's own course structure (S16, D40 option A), without an AIM-PRO export.

The teacher writes the phases and lessons of the course in the studio, or reads them from the plain outline
layout (``examples/teacher-led/README.md``) without a model. Either way the structure becomes a proposal by that
teacher, which the review inbox decides and applies like any other; the teacher may decide their own.

A proposal is read with the proposal it revises and the course's applied structure, each compared lesson by
lesson, lessons paired by their key. The Curator's syllabus has its own module (``syllabus``).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import Field
from starlette.exceptions import HTTPException

from learning.contracts import EntityRef, Record, Text
from learning.teacher_syllabus import (NoTeacherSyllabus, TeacherSyllabusComparison, TeacherSyllabusDraft, compare,
                                       parse_outline)
from services.api_common.auth import Principal
from services.api_common.contexts import READ_ERRORS, WRITE_ERRORS, context_reader, context_writer, open_context
from services.api_common.registry import ApiModule


# An outline is a page or two of text; a whole course of 96 lessons stays well below this.
OUTLINE_CHARS = 200_000


class TeacherSyllabusProposal(Record):
    """The teacher's whole structure; ``revises`` names the proposal it replaces; ``request_id`` makes a retry a
    replay."""
    request_id: Text
    draft: TeacherSyllabusDraft
    revises: Text | None = None


class ProposedStructure(Record):
    proposal: EntityRef


class Outline(Record):
    text: str = Field(min_length=1, max_length=OUTLINE_CHARS)


class TeacherSyllabusRecord(Record):
    proposal: EntityRef
    status: Text
    written_by: Text
    draft: TeacherSyllabusDraft
    # The pending or applied proposal this one revises.
    revises: EntityRef | None


class TeacherSyllabusView(Record):
    """A teacher syllabus proposal, the one it revises and the course's applied structure, compared."""
    syllabus: TeacherSyllabusRecord
    refined: TeacherSyllabusRecord | None
    compared_with_refined: TeacherSyllabusComparison | None
    course_design: Literal['NONE', 'TEACHER_SYLLABUS', 'OTHER']
    current: TeacherSyllabusRecord | None
    compared_with_current: TeacherSyllabusComparison


def _record(found) -> TeacherSyllabusRecord:
    return TeacherSyllabusRecord(proposal=found.proposal.ref, status=found.proposal.fields['status'],
                                 written_by=found.artifact.written_by, draft=found.artifact.draft,
                                 revises=found.artifact.revises)


def view(found, refined, current, design) -> TeacherSyllabusView:
    after = found.artifact.draft
    return TeacherSyllabusView(
        syllabus=_record(found), refined=refined and _record(refined),
        compared_with_refined=refined and compare(refined.artifact.draft, after),
        course_design=design, current=current and _record(current),
        compared_with_current=compare(current.artifact.draft if current else None, after))


router = APIRouter(tags=['teacher-syllabus'])


@router.post('/contexts/{context_id}/teacher-syllabus-outlines', response_model=TeacherSyllabusDraft,
             responses=WRITE_ERRORS,
             summary="Read the teacher's plain outline into a course structure, without a model; records nothing")
def read_outline(context_id: str, body: Outline, request: Request, principal: Principal = Depends(context_writer)):
    with open_context(request, context_id) as service:
        # Only a subject who may propose the structure reads an outline into one.
        service.authorize_jobs(context_id, principal.subject_key)
    return parse_outline(body.text)


@router.post('/contexts/{context_id}/teacher-syllabus-proposals', response_model=ProposedStructure,
             responses=WRITE_ERRORS, summary="Record the teacher's course structure as a proposal by that teacher")
def propose(context_id: str, body: TeacherSyllabusProposal, request: Request,
            principal: Principal = Depends(context_writer)):
    with open_context(request, context_id) as service:
        try:
            response = service.propose_teacher_syllabus(context_id, principal.subject_key, body.draft,
                                                        request_id=body.request_id, revises=body.revises)
        except NoTeacherSyllabus:
            raise HTTPException(404, 'No course structure proposal under this id') from None
    return ProposedStructure(proposal=response.proposal_refs[0])


@router.get('/contexts/{context_id}/teacher-syllabus-proposals/{proposal_id}', response_model=TeacherSyllabusView,
            responses=READ_ERRORS,
            summary='A course structure proposal, compared with the one it revises and the applied structure')
def proposal(context_id: str, proposal_id: str, request: Request, principal: Principal = Depends(context_reader)):
    with open_context(request, context_id) as service:
        try:
            found = service.teacher_syllabus_proposal(context_id, principal.subject_key, proposal_id)
        except NoTeacherSyllabus:
            raise HTTPException(404, 'No course structure proposal under this id') from None
    return view(*found)


MODULE = ApiModule('teacher-syllabus', router)
