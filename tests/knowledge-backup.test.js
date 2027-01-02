import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const html = fs.readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const start = html.indexOf('function cleanBackupText(');
const end = html.indexOf('\n      function cleanBackupRound(', start);
assert.notEqual(start, -1, 'cleanBackupText must exist in index.html');
assert.notEqual(end, -1, 'cleanBackupKnowledge must end before cleanBackupRound');
const helpers = html.slice(start, end);
const sandbox = { URL, Date };
vm.runInNewContext(helpers + '\nglobalThis.cleanBackupKnowledge = cleanBackupKnowledge;', sandbox);

const validatorStart = html.indexOf('function ensureUniqueBackupIds(');
const validatorEnd = html.indexOf('\n      async function importBackup(', validatorStart);
assert.notEqual(validatorStart, -1, 'backup validator must exist in index.html');
assert.notEqual(validatorEnd, -1, 'backup validator must end before importBackup');
sandbox.cleanBackupSession = value => value;
vm.runInNewContext(
  html.slice(validatorStart, validatorEnd) + '\nglobalThis.validateBackupPayload = validateBackupPayload;',
  sandbox
);

test('backup cleaner preserves valid typed relations without altering legacy fields', () => {
  const input = {
    id: 'claim-a',
    question: 'Original question',
    content: 'Original content',
    relations: [{
      targetId: 'claim-b',
      type: 'supports',
      createdAt: '2027-01-02T10:00:00Z',
      provenance: 'user',
      status: 'proposed',
      reason: 'Relevant supporting context.',
      confidence: 0.75
    }]
  };
  const cleaned = sandbox.cleanBackupKnowledge(input, 0);
  assert.equal(cleaned.question, 'Original question');
  assert.equal(cleaned.content, 'Original content');
  assert.deepEqual(JSON.parse(JSON.stringify(cleaned.relations)), input.relations);
});

test('backup cleaner rejects empty-userinfo evidence URLs', () => {
  const cleaned = sandbox.cleanBackupKnowledge({
    id: 'claim-empty-userinfo', question: 'Q', content: 'A',
    evidence: [{ title: 'Source', url: 'https://@example.org/private' }]
  }, 0);
  assert.equal(cleaned.evidence[0].url, '', 'empty userinfo must not be normalized into a public URL');
});

test('backup cleaner preserves source review metadata', () => {
  const input = {
    id: 'claim-review',
    question: 'Q',
    content: 'A',
    evidence: [{
      title: 'Source',
      url: 'https://alice:TopSecret@example.org/source',
      note: 'Original source note',
      checkedAt: '2027-01-02T10:00:00Z',
      method: 'Google Search grounding',
      claimVerification: 'needs_recheck_after_correction'
    }]
  };
  const cleaned = sandbox.cleanBackupKnowledge(input, 0);
  assert.equal(cleaned.evidence[0].url, '', 'credential-bearing URLs must not enter portable backups');
  assert.equal(cleaned.evidence[0].checkedAt, input.evidence[0].checkedAt);
  assert.equal(cleaned.evidence[0].method, input.evidence[0].method);
  assert.equal(cleaned.evidence[0].claimVerification, input.evidence[0].claimVerification);
});

test('backup cleaner rejects malformed and self-referencing typed relations', () => {
  const input = {
    id: 'claim-a',
    question: 'Q',
    content: 'A',
    relations: [
      { targetId: 'claim-a', type: 'related_to', createdAt: '2027-01-02T10:00:00Z',
        provenance: 'user', status: 'proposed', reason: 'Self link.' },
      { targetId: 'claim-b', type: 'unknown', createdAt: '2027-01-02T10:00:00Z',
        provenance: 'user', status: 'proposed', reason: 'Unknown type.' },
      { targetId: 'claim-c', type: 'supports', createdAt: 'not-a-date',
        provenance: 'user', status: 'proposed', reason: 'Bad date.' },
      null
    ]
  };
  const cleaned = sandbox.cleanBackupKnowledge(input, 0);
  assert.equal(cleaned.relations.length, 0);
});

test('backup import accepts relations only when every target exists', () => {
  const relation = {
    targetId: 'claim-b', type: 'supports', createdAt: '2027-01-02T10:00:00Z',
    provenance: 'user', status: 'proposed', reason: 'Supporting context.'
  };
  const payload = {
    format: 'besos-ai-backup', version: 3,
    knowledge: [
      { id: 'claim-a', question: 'A', content: 'A content', relations: [relation] },
      { id: 'claim-b', question: 'B', content: 'B content' }
    ]
  };
  const prepared = sandbox.validateBackupPayload(payload);
  assert.equal(prepared.knowledge[0].relations[0].targetId, 'claim-b');
});

test('backup import rejects dangling typed relation targets', () => {
  const payload = {
    format: 'besos-ai-backup', version: 3,
    knowledge: [{
      id: 'claim-a', question: 'A', content: 'A content',
      relations: [{
        targetId: 'missing', type: 'related_to', createdAt: '2027-01-02T10:00:00Z',
        provenance: 'user', status: 'proposed', reason: 'Missing target.'
      }]
    }]
  };
  assert.throws(() => sandbox.validateBackupPayload(payload), /არარსებულ ჩანაწერს/);
});

test('backup import rejects duplicate IDs when typed relations exist', () => {
  const payload = {
    format: 'besos-ai-backup', version: 3,
    knowledge: [
      { id: 'duplicate', question: 'A', content: 'A content', relations: [{
        targetId: 'other', type: 'related_to', createdAt: '2027-01-02T10:00:00Z',
        provenance: 'user', status: 'proposed', reason: 'Ambiguous target.'
      }] },
      { id: 'duplicate', question: 'B', content: 'B content' },
      { id: 'other', question: 'C', content: 'C content' }
    ]
  };
  assert.throws(() => sandbox.validateBackupPayload(payload), /დუბლირებული ID/);
});

test('backup cleaner rejects self-links against generated fallback IDs', () => {
  const cleaned = sandbox.cleanBackupKnowledge({
    question: 'Q',
    content: 'A',
    relations: [{
      targetId: 'restored-1', type: 'related_to', createdAt: '2027-01-02T10:00:00Z',
      provenance: 'user', status: 'proposed', reason: 'Self link through fallback ID.'
    }]
  }, 0);
  assert.equal(cleaned.id, 'restored-1');
  assert.equal(cleaned.relations.length, 0);
});

test('session evidence collector rejects empty-userinfo URLs before URL normalization', () => {
  const start = html.indexOf('function kbEvidenceFromSession(');
  const end = html.indexOf('\n      function kbSnapshot(', start);
  assert.notEqual(start, -1, 'session evidence collector must exist');
  assert.notEqual(end, -1, 'session evidence collector must end before kbSnapshot');
  const local = { URL, backupUrlHasCredentials: value => /^[a-z][a-z0-9+.-]*:\/\/[^/?#]*@/i.test(String(value || '').trim()) };
  vm.runInNewContext(html.slice(start, end) + '\nglobalThis.collect = kbEvidenceFromSession;', local);
  const result = local.collect({ factCheck: { status: 'done', sources: [
    { title: 'Private', url: 'https://@example.org/private' },
    { title: 'Public', url: 'https://example.org/public' }
  ] } });
  assert.equal(result.length, 1);
  assert.equal(result[0].url, 'https://example.org/public');
});

const relationSourceStart = html.indexOf('function kbReviewSuggestedRelation(');
const relationSourceEnd = html.indexOf('\n      function kbSafeTrust(', relationSourceStart);
assert.notEqual(relationSourceStart, -1, 'typed relation review handler must exist in index.html');
assert.notEqual(relationSourceEnd, -1, 'typed relation review handler must end before kbSafeTrust');
const relationState = { items: [] };
const relationSandbox = {
  Date,
  loadKnowledge: () => relationState.items,
  kbEnrich: item => ({ ...item }),
  kbRelated: (item, all) => {
    const target = all.find(x => String(x.id) !== String(item.id));
    return target ? [{ item: target, common: ['ai', 'business'], score: 0.5 }] : [];
  },
  kbPossibleConflict: () => [],
  kbRecordLearning: (item, kind, note) => [...(item.learning || []), { kind, note }],
  saveKnowledge: items => { relationState.items = items; return true; },
  renderKnowledgeList: () => {}
};
vm.runInNewContext(
  html.slice(relationSourceStart, relationSourceEnd) + '\nglobalThis.reviewRelation = kbReviewSuggestedRelation;',
  relationSandbox
);

test('user can accept and later reject a proposed typed relation without duplicates', () => {
  relationState.items = [
    { id: 'claim-a', question: 'AI business', content: 'A', relations: [] },
    { id: 'claim-b', question: 'AI business trends', content: 'B' }
  ];
  assert.equal(relationSandbox.reviewRelation('claim-a', 'claim-b', 'related_to', 'accepted'), true);
  let source = relationState.items.find(x => x.id === 'claim-a');
  assert.equal(source.relations.length, 1);
  assert.equal(source.relations[0].status, 'accepted');
  assert.equal(source.relations[0].provenance, 'user');
  assert.ok(source.relations[0].reason.includes('მომხმარებელმა'));

  assert.equal(relationSandbox.reviewRelation('claim-a', 'claim-b', 'related_to', 'rejected'), true);
  source = relationState.items.find(x => x.id === 'claim-a');
  assert.equal(source.relations.length, 1);
  assert.equal(source.relations[0].status, 'rejected');
});

const contextSourceStart = html.indexOf('function kbAcceptedRelationContext(');
const contextSourceEnd = html.indexOf('\n      function kbSafeTrust(', contextSourceStart);
assert.notEqual(contextSourceStart, -1, 'accepted relation context builder must exist');
assert.notEqual(contextSourceEnd, -1, 'accepted relation context builder must end before kbSafeTrust');
const contextSandbox = {};
vm.runInNewContext(
  html.slice(contextSourceStart, contextSourceEnd) + '\nglobalThis.buildRelationContext = kbAcceptedRelationContext;',
  contextSandbox
);

test('relation review requires the suggested contradiction type for conflicts', () => {
  relationState.items = [
    { id: 'claim-a', question: 'AI business', content: 'A', relations: [] },
    { id: 'claim-b', question: 'AI business trends', content: 'B' }
  ];
  relationSandbox.kbPossibleConflict = (source, all) => [
    { item: all.find(x => x.id === 'claim-b') }
  ];
  assert.equal(relationSandbox.reviewRelation('claim-a', 'claim-b', 'related_to', 'accepted'), false);
  assert.equal(relationState.items[0].relations.length, 0);
  assert.equal(relationSandbox.reviewRelation('claim-a', 'claim-b', 'contradicts', 'accepted'), true);
  assert.equal(relationState.items[0].relations[0].type, 'contradicts');
  relationSandbox.kbPossibleConflict = () => [];
});

const deleteSourceStart = html.indexOf('function kbDeleteKnowledgeRecord(');
const deleteSourceEnd = html.indexOf('\n      function kbAcceptedRelationContext(', deleteSourceStart);
assert.notEqual(deleteSourceStart, -1, 'knowledge deletion helper must exist');
assert.notEqual(deleteSourceEnd, -1, 'knowledge deletion helper must end before relation context builder');
const deleteState = { items: [] };
const deleteSandbox = {
  loadKnowledge: () => deleteState.items,
  kbEnrich: item => ({ ...item }),
  kbRecordLearning: (item, kind, note) => [...(item.learning || []), { kind, note }],
  saveKnowledge: items => { deleteState.items = items; return true; },
  renderKnowledgeList: () => {}
};
vm.runInNewContext(
  html.slice(deleteSourceStart, deleteSourceEnd) + '\nglobalThis.deleteRecord = kbDeleteKnowledgeRecord;',
  deleteSandbox
);

const correctionSourceStart = html.indexOf('function kbApplyCorrection(');
const correctionSourceEnd = html.indexOf('\n      function kbMarkUseful(', correctionSourceStart);
assert.notEqual(correctionSourceStart, -1, 'knowledge correction handler must exist');
assert.notEqual(correctionSourceEnd, -1, 'knowledge correction handler must end before kbMarkUseful');
const correctionState = { items: [] };
const correctionSandbox = {
  Date,
  prompt: () => 'Corrected information',
  alert: () => {},
  loadKnowledge: () => correctionState.items,
  kbEnrich: item => ({ ...item }),
  kbSnapshot: (item, action, note) => [...(item.revisions || []), { action, note, content: item.content }],
  kbRecordLearning: (item, kind, note) => [...(item.learning || []), { kind, note }],
  kbTokens: () => ['corrected'],
  saveKnowledge: items => { correctionState.items = items; return true; },
  renderKnowledgeList: () => {}
};
vm.runInNewContext(
  html.slice(correctionSourceStart, correctionSourceEnd) + '\nglobalThis.applyCorrection = kbApplyCorrection;',
  correctionSandbox
);

test('correcting a claim marks inbound and outbound accepted relations for review', () => {
  correctionState.items = [
    { id: 'claim-a', question: 'A', content: 'A content', relations: [{
      targetId: 'claim-b', type: 'supports', createdAt: '2027-01-02T10:00:00Z',
      provenance: 'user', status: 'accepted', reason: 'User accepted support.'
    }] },
    { id: 'claim-b', question: 'B', content: 'B content', evidence: [{ url: 'https://example.org/b', title: 'B source' }], relations: [{
      targetId: 'claim-c', type: 'related_to', createdAt: '2027-01-02T10:00:00Z',
      provenance: 'user', status: 'accepted', reason: 'User accepted relation.'
    }] },
    { id: 'claim-c', question: 'C', content: 'C content' }
  ];
  correctionSandbox.applyCorrection('claim-b');
  const source = correctionState.items.find(x => x.id === 'claim-a');
  const corrected = correctionState.items.find(x => x.id === 'claim-b');
  assert.equal(source.relations[0].status, 'needs_review');
  assert.equal(corrected.relations[0].status, 'needs_review');
  assert.ok(source.learning[0].note.includes('accepted'));
  assert.ok(corrected.learning.some(x => x.kind === 'მომხმარებლის შესწორება'));
  assert.ok(corrected.learning.some(x => x.kind === 'კავშირები ხელახლა შესამოწმებელია'));
  assert.equal(corrected.evidence[0].claimVerification, 'needs_recheck_after_correction');
});

test('deleting a knowledge target removes inbound links and preserves their history', () => {
  deleteState.items = [
    { id: 'claim-a', question: 'Source claim', content: 'A', relations: [{
      targetId: 'claim-b', type: 'contradicts', createdAt: '2027-01-02T10:00:00Z',
      provenance: 'user', status: 'accepted', reason: 'User reviewed contradiction.'
    }] },
    { id: 'claim-b', question: 'Deleted claim', content: 'B' }
  ];
  assert.equal(deleteSandbox.deleteRecord('claim-b'), true);
  assert.equal(deleteState.items.length, 1);
  assert.equal(deleteState.items[0].relations.length, 0);
  assert.ok(deleteState.items[0].learning[0].note.includes('Deleted claim'));
  assert.ok(deleteState.items[0].learning[0].note.includes('contradicts'));
});

test('a relation marked for review can be rejected even if it no longer matches heuristics', () => {
  relationState.items = [
    { id: 'claim-a', question: 'Updated claim', content: 'A', relations: [{
      targetId: 'claim-b', type: 'related_to', createdAt: '2027-01-02T10:00:00Z',
      provenance: 'user', status: 'needs_review', reason: 'Previously accepted.'
    }] },
    { id: 'claim-b', question: 'Old related claim', content: 'B' }
  ];
  relationSandbox.kbRelated = () => [];
  assert.equal(relationSandbox.reviewRelation('claim-a', 'claim-b', 'related_to', 'rejected'), true);
  assert.equal(relationState.items[0].relations[0].status, 'rejected');
  relationSandbox.kbRelated = (item, all) => {
    const target = all.find(x => String(x.id) !== String(item.id));
    return target ? [{ item: target, common: ['ai', 'business'], score: 0.5 }] : [];
  };
});

test('AI context includes only user-accepted typed relations', () => {
  const item = {
    id: 'claim-a',
    relations: [
      { targetId: 'claim-b', type: 'supports', status: 'accepted', provenance: 'user', reason: 'User accepted.' },
      { targetId: 'claim-c', type: 'contradicts', status: 'accepted', provenance: 'assistant', reason: 'Assistant marked it accepted.' },
      { targetId: 'claim-d', type: 'related_to', status: 'proposed', provenance: 'user', reason: 'Not yet reviewed.' },
      { targetId: 'claim-e', type: 'related_to', status: 'rejected', provenance: 'user', reason: 'User rejected.' }
    ]
  };
  const all = [
    item,
    { id: 'claim-b', question: 'Supporting claim', content: 'Supporting content' },
    { id: 'claim-c', question: 'Assistant accepted claim', content: 'Assistant accepted content' },
    { id: 'claim-d', question: 'Proposed claim', content: 'Proposed content' },
    { id: 'claim-e', question: 'Rejected claim', content: 'Rejected content' }
  ];
  const result = contextSandbox.buildRelationContext(item, all);
  assert.ok(result.includes('ამყარებს → Supporting claim'));
  assert.ok(result.includes('Supporting content'));
  assert.equal(result.includes('Assistant accepted claim'), false);
  assert.equal(result.includes('Proposed claim'), false);
  assert.equal(result.includes('Rejected claim'), false);
});

const categoryStart = html.indexOf('function kbCategory(text)');
const categoryEnd = html.indexOf('\n      function kbEnrich(', categoryStart);
assert.notEqual(categoryStart, -1, 'knowledge category classifier must exist');
assert.notEqual(categoryEnd, -1, 'knowledge category classifier must end before kbEnrich');
const categorySandbox = {};
vm.runInNewContext(
  html.slice(categoryStart, categoryEnd) + '\nglobalThis.classifyCategory = kbCategory;',
  categorySandbox
);

test('Bero AI project name is recognized by the knowledge category classifier', () => {
  assert.equal(categorySandbox.classifyCategory('Bero AI'), 'პროექტი');
});

test('app, Worker config and deployment workflow share one build version', () => {
  const workerConfig = fs.readFileSync(new URL('../worker/wrangler.toml', import.meta.url), 'utf8');
  const deployWorkflow = fs.readFileSync(new URL('../.github/workflows/deploy-worker.yml', import.meta.url), 'utf8');
  const appVersion = html.match(/expectedWorkerBuild='([^']+)'/)?.[1];
  const configVersion = workerConfig.match(/^BUILD_VERSION = "([^"]+)"/m)?.[1];
  const deployVersion = deployWorkflow.match(/EXPECTED_BUILD_VERSION: ([^\n]+)/)?.[1].trim();
  assert.ok(appVersion);
  assert.equal(configVersion, appVersion);
  assert.equal(deployVersion, appVersion);
});

test('legacy backup records without relations remain unchanged in shape', () => {
  const cleaned = sandbox.cleanBackupKnowledge({
    id: 'legacy-1', question: 'Q', content: 'A'
  }, 0);
  assert.equal(Object.hasOwn(cleaned, 'relations'), false);
});
