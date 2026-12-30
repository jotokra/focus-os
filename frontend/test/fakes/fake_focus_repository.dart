import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';

class FakeFocusRepository implements FocusRepository {
  FakeFocusRepository({
    List<TaskItem>? initialTasks,
    List<CalendarEvent>? initialCalendar,
    List<DoneItem>? initialDoneItems,
    List<BrainDump>? initialDumps,
    List<VaultSearchHit>? initialVaultHits,
    Map<String, VaultNote>? initialVaultNotes,
    List<ApprovalItem>? initialApprovals,
  }) : tasks = List<TaskItem>.from(initialTasks ?? _defaultTasks),
       calendar = List<CalendarEvent>.from(initialCalendar ?? _defaultCalendar),
       doneItems = List<DoneItem>.from(initialDoneItems ?? const []),
       dumps = List<BrainDump>.from(initialDumps ?? const []),
       vaultHits = List<VaultSearchHit>.from(
         initialVaultHits ?? _defaultVaultHits,
       ),
       vaultNotes = Map<String, VaultNote>.from(
         initialVaultNotes ?? _defaultVaultNotes,
       ),
       approvals = List<ApprovalItem>.from(
         initialApprovals ?? _defaultApprovals,
       );

  final List<TaskItem> tasks;
  final List<CalendarEvent> calendar;
  final List<DoneItem> doneItems;
  final List<BrainDump> dumps;
  final List<VaultSearchHit> vaultHits;
  final Map<String, VaultNote> vaultNotes;
  final List<ApprovalItem> approvals;
  FocusSession? activeSession;

  int _idCounter = 100;

  static final List<TaskItem> _defaultTasks = [
    const TaskItem(
      id: 'task-qw',
      title: 'Reply to dentist confirmation text',
      isTop3: false,
      isQuickWin: true,
      estMinutes: 2,
      bufferMinutes: 0,
      firstStep: 'Open Messages and send "Yes, confirmed!"',
      createdAt: '2026-12-30T08:00:00Z',
      updatedAt: '2026-12-30T08:00:00Z',
    ),
    const TaskItem(
      id: 'task-1',
      title: 'File quarterly tax receipt',
      isTop3: true,
      estMinutes: 15,
      bufferMinutes: 5,
      firstStep: 'Open Downloads and locate December PDF',
      createdAt: '2026-12-30T08:01:00Z',
      updatedAt: '2026-12-30T08:01:00Z',
    ),
    const TaskItem(
      id: 'task-2',
      title: 'Prepare sprint demo notes',
      isTop3: true,
      estMinutes: 25,
      bufferMinutes: 10,
      firstStep: 'Write 3 bullet points in Daily note',
      createdAt: '2026-12-30T08:02:00Z',
      updatedAt: '2026-12-30T08:02:00Z',
    ),
    const TaskItem(
      id: 'task-3',
      title: 'Order standing desk cable tray',
      isTop3: true,
      estMinutes: 10,
      bufferMinutes: 5,
      firstStep: 'Check desk width with tape measure',
      createdAt: '2026-12-30T08:03:00Z',
      updatedAt: '2026-12-30T08:03:00Z',
    ),
    const TaskItem(
      id: 'task-other',
      title: 'Sort old USB cables drawer',
      isTop3: false,
      estMinutes: 20,
      bufferMinutes: 10,
      firstStep: 'Grab a small box for spares',
      createdAt: '2026-12-30T08:04:00Z',
      updatedAt: '2026-12-30T08:04:00Z',
    ),
  ];

  static final List<CalendarEvent> _defaultCalendar = [
    const CalendarEvent(
      id: 'cal-1',
      title: 'Architecture Sync',
      startAt: '2026-12-30T10:00:00Z',
      endAt: '2026-12-30T10:30:00Z',
      location: 'Meet',
      updatedAt: '2026-12-30T07:00:00Z',
    ),
    const CalendarEvent(
      id: 'cal-2',
      title: 'Protected Deep Work Block',
      startAt: '2026-12-30T14:00:00Z',
      endAt: '2026-12-30T15:30:00Z',
      updatedAt: '2026-12-30T07:00:00Z',
    ),
  ];

  static final List<VaultSearchHit> _defaultVaultHits = [
    const VaultSearchHit(
      relPath: 'HowTo/adhd-morning-reset.md',
      title: 'ADHD Morning Reset',
      score: 0.94,
      excerpt: 'Start with a single 2-minute win before checking email.',
      frontmatter: {
        'tags': ['adhd', 'rituals'],
      },
      headings: ['Step 1', 'Buffers'],
    ),
    const VaultSearchHit(
      relPath: 'Daily/2026-12-30.md',
      title: '2026-12-30 Daily Log',
      score: 0.81,
      excerpt: 'Focus OS V1 cockpit testing and shipping notes.',
      frontmatter: {
        'tags': ['daily'],
      },
      headings: ['Wins'],
    ),
  ];

  static final Map<String, VaultNote> _defaultVaultNotes = {
    'HowTo/adhd-morning-reset.md': const VaultNote(
      relPath: 'HowTo/adhd-morning-reset.md',
      title: 'ADHD Morning Reset',
      content:
          '# ADHD Morning Reset\n\nStart with a single 2-minute win before opening chat or email.\n\n- Drink water\n- Pick Top 3 only',
      frontmatter: {
        'tags': ['adhd', 'rituals'],
      },
      wordCount: 22,
    ),
    'Daily/2026-12-30.md': const VaultNote(
      relPath: 'Daily/2026-12-30.md',
      title: '2026-12-30 Daily Log',
      content: '# 2026-12-30\n\nFocus OS V1 cockpit testing and shipping.',
      frontmatter: {
        'tags': ['daily'],
      },
      wordCount: 9,
    ),
  };

  static final List<ApprovalItem> _defaultApprovals = [
    const ApprovalItem(
      id: 'apr-1',
      kind: 'ebay_listing',
      title: 'Publish Keychron K2 Keyboard Draft',
      summary: 'Polished photos ready with €65 suggested buy-it-now price.',
      status: 'pending',
      payload: {'marketplace': 'EBAY_DE', 'price_eur': 65, 'condition': 'Used'},
      createdAt: '2026-12-30T09:00:00Z',
    ),
    const ApprovalItem(
      id: 'apr-2',
      kind: 'email_cancel',
      title: 'Cancel unused streaming trial',
      summary: 'Draft cancellation email ready to send before renewal.',
      status: 'pending',
      payload: {'to': 'support@example.com', 'monthly_saving_eur': 14.99},
      createdAt: '2026-12-30T09:15:00Z',
    ),
  ];

  @override
  Future<TodayDashboard> fetchTodayDashboard() async {
    final openTasks = tasks.where((t) => !t.isDone).toList();
    final quickWin = openTasks.cast<TaskItem?>().firstWhere(
      (t) => t!.isQuickWin,
      orElse: () => null,
    );
    final top3 = openTasks
        .where((t) => t.isTop3 && t.id != quickWin?.id)
        .take(3)
        .toList();
    final top3Ids = top3.map((t) => t.id).toSet();
    final others = openTasks
        .where((t) => t.id != quickWin?.id && !top3Ids.contains(t.id))
        .toList();

    return TodayDashboard(
      date: '2026-12-30',
      top3: top3,
      quickWin: quickWin,
      otherTasks: others,
      calendar: List<CalendarEvent>.unmodifiable(calendar),
      activeSession: activeSession,
      doneTodayCount: doneItems.length,
      pendingApprovalsCount: approvals.where((a) => a.isPending).length,
    );
  }

  @override
  Future<DoneList> fetchDoneList() async {
    return DoneList(
      date: '2026-12-30',
      count: doneItems.length,
      items: List<DoneItem>.unmodifiable(doneItems),
    );
  }

  @override
  Future<TaskItem> createTask(TaskCreateRequest request) async {
    final id = 'task-${++_idCounter}';
    final created = TaskItem(
      id: id,
      title: request.title,
      notes: request.notes,
      isTop3: request.isTop3,
      isQuickWin: request.isQuickWin,
      estMinutes: request.estMinutes,
      bufferMinutes: request.bufferMinutes,
      firstStep: request.firstStep,
      createdAt: '2026-12-30T10:00:00Z',
      updatedAt: '2026-12-30T10:00:00Z',
    );
    tasks.insert(0, created);
    return created;
  }

  @override
  Future<TaskItem> updateTask(String taskId, TaskUpdateRequest request) async {
    final index = tasks.indexWhere((t) => t.id == taskId);
    final updated = tasks[index].copyWith(
      title: request.title,
      notes: request.notes,
      status: request.status,
      isTop3: request.isTop3,
      isQuickWin: request.isQuickWin,
      estMinutes: request.estMinutes,
      bufferMinutes: request.bufferMinutes,
      firstStep: request.firstStep,
    );
    tasks[index] = updated;
    return updated;
  }

  @override
  Future<TaskItem> completeTask(String taskId) async {
    final index = tasks.indexWhere((t) => t.id == taskId);
    final done = tasks[index].copyWith(
      status: 'done',
      completedAt: '2026-12-30T11:00:00Z',
    );
    tasks[index] = done;
    doneItems.insert(
      0,
      DoneItem(
        kind: 'task',
        title: done.title,
        completedAt: '2026-12-30T11:00:00Z',
        detail: done.firstStep,
      ),
    );
    return done;
  }

  @override
  Future<void> deleteTask(String taskId) async {
    tasks.removeWhere((t) => t.id == taskId);
  }

  @override
  Future<FocusSession> startFocusSession(
    FocusSessionStartRequest request,
  ) async {
    final now = DateTime.now().toUtc();
    final ends = now.add(Duration(minutes: request.durationMinutes));
    activeSession = FocusSession(
      id: 'sess-${++_idCounter}',
      taskId: request.taskId,
      taskTitle: request.taskTitle,
      mode: request.mode,
      durationMinutes: request.durationMinutes,
      status: 'active',
      currentStep: request.currentStep,
      startedAt: now.toIso8601String(),
      endsAt: ends.toIso8601String(),
    );
    return activeSession!;
  }

  @override
  Future<FocusSession> checkinFocusSession(
    String sessionId,
    FocusSessionCheckinRequest request,
  ) async {
    final current = activeSession!;
    activeSession = FocusSession(
      id: current.id,
      taskId: current.taskId,
      taskTitle: current.taskTitle,
      mode: current.mode,
      durationMinutes: current.durationMinutes,
      status: current.status,
      currentStep: request.nextStep.isNotEmpty
          ? request.nextStep
          : current.currentStep,
      checkins: [
        ...current.checkins,
        FocusCheckin(
          at: DateTime.now().toUtc().toIso8601String(),
          note: request.note,
          nextStep: request.nextStep,
        ),
      ],
      startedAt: current.startedAt,
      endsAt: current.endsAt,
    );
    return activeSession!;
  }

  @override
  Future<FocusSession> completeFocusSession(
    String sessionId,
    FocusSessionCompleteRequest request,
  ) async {
    final current = activeSession!;
    final finished = FocusSession(
      id: current.id,
      taskId: current.taskId,
      taskTitle: current.taskTitle,
      mode: current.mode,
      durationMinutes: current.durationMinutes,
      status: 'completed',
      currentStep: current.currentStep,
      checkins: current.checkins,
      outcome: request.outcome,
      startedAt: current.startedAt,
      endsAt: current.endsAt,
      completedAt: DateTime.now().toUtc().toIso8601String(),
    );
    doneItems.insert(
      0,
      DoneItem(
        kind: 'focus_session',
        title: 'Focus: ${current.taskTitle}',
        completedAt: finished.completedAt!,
        detail: request.outcome,
      ),
    );
    if (request.markTaskDone && current.taskId != null) {
      await completeTask(current.taskId!);
    }
    activeSession = null;
    return finished;
  }

  @override
  Future<BrainDump> createBrainDump(BrainDumpCreateRequest request) async {
    final dump = BrainDump(
      id: 'dump-${++_idCounter}',
      rawText: request.rawText,
      source: request.source,
      status: 'triaged',
      summary: 'Triaged into 2 focused actions with realistic buffers.',
      providerUsed: 'heuristic',
      quickWinStep: 'Open the tax portal tab and sign in (2m)',
      suggestions: const [
        TriagedTaskSuggestion(
          title: 'Submit tax form',
          estMinutes: 20,
          bufferMinutes: 10,
          firstStep: 'Open the tax portal tab and sign in',
          isTop3: true,
          isQuickWin: true,
        ),
        TriagedTaskSuggestion(
          title: 'Call plumber about kitchen tap',
          estMinutes: 10,
          bufferMinutes: 5,
          firstStep: 'Look up plumber phone number in Contacts',
          isTop3: true,
        ),
      ],
      vaultPath: request.saveToVault ? 'Inbox/2026-12-30-brain-dump.md' : null,
      createdAt: '2026-12-30T11:30:00Z',
    );
    dumps.insert(0, dump);
    return dump;
  }

  @override
  Future<List<BrainDump>> listBrainDumps() async {
    return List<BrainDump>.unmodifiable(dumps);
  }

  @override
  Future<VaultSearchResponse> searchVault({
    required String query,
    String mode = 'hybrid',
    int limit = 15,
  }) async {
    final q = query.trim().toLowerCase();
    final filtered = q.isEmpty
        ? vaultHits
        : vaultHits
              .where(
                (h) =>
                    h.title.toLowerCase().contains(q) ||
                    h.excerpt.toLowerCase().contains(q) ||
                    h.relPath.toLowerCase().contains(q),
              )
              .toList();
    return VaultSearchResponse(
      query: query,
      mode: mode,
      totalIndexed: vaultNotes.length,
      hits: filtered.take(limit).toList(),
    );
  }

  @override
  Future<VaultNote> fetchVaultNote(String relPath) async {
    return vaultNotes[relPath]!;
  }

  @override
  Future<VaultNote> appendVaultNote(VaultAppendRequest request) async {
    final existing = vaultNotes[request.relPath]!;
    final section = request.heading != null
        ? '\n\n## ${request.heading}\n${request.markdown}'
        : '\n\n${request.markdown}';
    final updated = VaultNote(
      relPath: existing.relPath,
      title: existing.title,
      content: '${existing.content}$section',
      frontmatter: existing.frontmatter,
      wordCount: existing.wordCount + request.markdown.split(' ').length,
    );
    vaultNotes[request.relPath] = updated;
    return updated;
  }

  @override
  Future<VaultIndexStats> reindexVault() async {
    return VaultIndexStats(
      vaultPath: '/tmp/vault',
      indexedCount: vaultNotes.length,
      updatedCount: 1,
      removedCount: 0,
      durationMs: 14.2,
    );
  }

  @override
  Future<List<ApprovalItem>> listApprovals() async {
    return List<ApprovalItem>.unmodifiable(approvals);
  }

  @override
  Future<ApprovalItem> decideApproval(
    String approvalId,
    ApprovalDecisionRequest request,
  ) async {
    final idx = approvals.indexWhere((a) => a.id == approvalId);
    final updated = approvals[idx].copyWith(
      status: request.decision,
      decisionNotes: request.notes,
      decidedAt: '2026-12-30T12:00:00Z',
    );
    approvals[idx] = updated;
    return updated;
  }
}
