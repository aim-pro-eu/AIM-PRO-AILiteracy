import { ROOT } from './stack/paths.mjs';
import { approveAndApply, en, expect, expectAccessible, newCourse, test } from './support';

const COURSE = 'cell-biology';
const OUTLINE = `${ROOT}examples/teacher-led/biology/outline.md`;
const TITLE = 'Cell biology for first-year students';

// Acceptance (S16, D40): a course created without an upload gets its teacher's structure, imported from the
// outline without a model, reviewed, decided and applied by the teacher; a revision is compared lesson by lesson.
test('a teacher imports the outline of a course without an AIM-PRO model, applies it and revises it', async ({ page }) => {
  await newCourse(page, COURSE);
  await page.getByRole('link', { name: en.build.teacherLed.write }).click();
  await expect(page.getByRole('heading', { name: en.structure.heading, level: 1 })).toBeVisible();
  await expectAccessible(page);

  await page.getByLabel(en.structure.import.file).setInputFiles(OUTLINE);
  await expect(page.getByLabel(en.structure.import.text)).toHaveValue(/## Phase 1: The cell and its parts/);
  await page.getByRole('button', { name: en.structure.import.submit }).click();
  await expect(page.getByText(en.structure.import.read)).toBeVisible();
  await expect(page.getByTestId('structure-phase')).toHaveCount(2);
  await expect(page.getByTestId('structure-lesson')).toHaveCount(5);
  await expectAccessible(page);
  await page.getByRole('button', { name: en.structure.submit }).click();

  await expect(page.getByRole('heading', { name: en.review.proposal.title, level: 1 })).toBeVisible();
  await expect(page.getByText(en.structure.view.title)).toBeVisible();
  const words = page.getByRole('region', { name: `The course structure: ${TITLE}` });
  await expect(words).toContainText('Students follow the path from a gene to a protein.');
  await expect(words).toContainText('Use the genetic code table to translate a short mRNA sequence.');
  const current = page.getByRole('region', { name: en.structure.compare.currentHeading });
  await expect(current).toContainText(en.structure.compare.none);
  await expect(current.locator('[data-status="ADDED"]')).toHaveCount(5);
  await page.locator('details').evaluateAll((all) => all.forEach((details) => { (details as HTMLDetailsElement).open = true; }));
  await expectAccessible(page);
  await approveAndApply(page);

  // The course overview shows the structure by phase, in the teacher's words; no agent ran.
  await page.goto(`/studio/contexts/${COURSE}/course`);
  const structure = page.getByRole('region', { name: en.course.structure.heading });
  await expect(structure).toContainText(`Course structure in use: ${TITLE}`);
  await expect(structure).toContainText('Phase 2: Information and energy in the cell');
  await expect(structure).toContainText('Students compare the two kinds of cell division and what each one is for.');
  const outcomes = page.getByRole('region', { name: en.course.outcomes.heading });
  await expect(outcomes).toContainText('Describe the main differences between prokaryotic and eukaryotic cells.');
  await expect(outcomes).toContainText('Explain the role of ATP as the energy currency of the cell.');
  await expectAccessible(page);

  // A new version, compared with the applied structure lesson by lesson.
  await page.getByRole('link', { name: en.course.reviseStructure }).click();
  const third = page.getByTestId('structure-lesson').nth(2);
  await third.getByLabel(en.structure.field.purpose).fill('Students follow a gene to its protein, step by step.');
  await page.getByRole('button', { name: en.structure.submit }).click();
  const compared = page.getByRole('region', { name: en.structure.compare.currentHeading });
  await expect(compared).toContainText(`The course follows “${TITLE}”.`);
  await expect(compared.locator('[data-status="CHANGED"]')).toHaveCount(1);
  await expect(compared.locator('[data-status="CHANGED"]')).toContainText('Students follow a gene to its protein, step by step.');
  await expect(compared.locator('[data-status="UNCHANGED"]')).toHaveCount(4);
  await expect(page.getByRole('region', { name: en.structure.compare.refinedHeading })).toBeVisible();
  await approveAndApply(page);
  await page.goto(`/studio/contexts/${COURSE}/course`);
  await expect(page.getByRole('region', { name: en.course.structure.heading }))
    .toContainText('Students follow a gene to its protein, step by step.');
});

test('the seeded teacher-led courses show their structure, applied or pending', async ({ page, seed }) => {
  await page.goto('/studio/');
  await page.getByTestId('course-list').getByRole('link', { name: seed.teacher_courses.biology, exact: true }).click();
  const structure = page.getByRole('region', { name: en.course.structure.heading });
  await expect(structure).toContainText(`Course structure in use: ${TITLE}`);
  await expect(structure).toContainText('Cellular respiration and photosynthesis');
  await expect(page.getByRole('heading', { name: en.course.outcomes.competencesHeading, exact: true })).toHaveCount(0);

  await page.goto(`/studio/contexts/${seed.teacher_courses['software-engineering']}/review`);
  await page.getByRole('region', { name: en.review.inbox.pendingHeading }).getByRole('link').first().click();
  await expect(page.getByText(en.structure.view.title)).toBeVisible();
  await expect(page.getByRole('region', { name: 'The course structure: Introduction to software engineering' }))
    .toBeVisible();
  await expect(page.getByRole('button', { name: en.review.decision.submit })).toBeVisible();
});
