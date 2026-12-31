import 'dart:async';

import 'package:flutter/foundation.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';

/// ViewModel managing the Visual Today Dashboard, Focus Timer, and Did-Do list.
class TodayViewModel extends ChangeNotifier {
  TodayViewModel({
    required this._repository,
    this.onPendingApprovalsChanged,
  });

  final FocusRepository _repository;
  final void Function(int pendingCount)? onPendingApprovalsChanged;

  TodayDashboard? _dashboard;
  TodayDashboard? get dashboard => _dashboard;

  DoneList? _doneList;
  DoneList? get doneList => _doneList;

  BriefingItem? _morningBriefing;
  BriefingItem? get morningBriefing => _morningBriefing;

  bool _isRefreshingBriefing = false;
  bool get isRefreshingBriefing => _isRefreshingBriefing;

  bool _showDoneList = false;
  bool get showDoneList => _showDoneList;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  bool _isBusy = false;
  bool get isBusy => _isBusy;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  String? _statusBanner;
  String? get statusBanner => _statusBanner;

  /// Isolated 1-second timer countdown so check-in fields don't rebuild on ticks.
  final ValueNotifier<int> remainingSecondsNotifier = ValueNotifier<int>(0);

  /// Live-region milestone announcements (session start, 1 min left, time's up).
  final ValueNotifier<String?> timerMilestoneNotifier = ValueNotifier<String?>(
    null,
  );

  int get remainingSeconds => remainingSecondsNotifier.value;

  Timer? _ticker;
  bool _disposed = false;

  FocusSession? get activeSession => _dashboard?.activeSession;

  void _safeNotify() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  void clearBanner() {
    _statusBanner = null;
    _safeNotify();
  }

  void clearError() {
    _errorMessage = null;
    _safeNotify();
  }

  Future<void> loadAll() async {
    _isLoading = true;
    _errorMessage = null;
    _safeNotify();

    try {
      final results = await Future.wait<dynamic>([
        _repository.fetchTodayDashboard(),
        _repository.fetchDoneList(),
        _loadLatestMorningBriefingSafe(),
      ]);
      _dashboard = results[0] as TodayDashboard;
      _doneList = results[1] as DoneList;
      _morningBriefing = results[2] as BriefingItem?;
      onPendingApprovalsChanged?.call(_dashboard!.pendingApprovalsCount);
      _syncTimerFromSession(_dashboard?.activeSession);
    } catch (e) {
      _errorMessage = 'Could not load today\'s cockpit: $e';
    } finally {
      _isLoading = false;
      _safeNotify();
    }
  }

  Future<BriefingItem?> _loadLatestMorningBriefingSafe() async {
    try {
      return await _repository.fetchLatestBriefing(kind: 'morning_briefing');
    } catch (_) {
      return null;
    }
  }

  Future<void> refreshMorningBriefing() async {
    _isRefreshingBriefing = true;
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.runRitual('morning_briefing');
      _morningBriefing = await _loadLatestMorningBriefingSafe();
      _statusBanner = 'Morning Briefing refreshed.';
    } catch (e) {
      _errorMessage = 'Could not refresh morning briefing: $e';
    } finally {
      _isRefreshingBriefing = false;
      _safeNotify();
    }
  }

  Future<void> setShowDoneList(bool showDone) async {
    if (_showDoneList == showDone) return;
    _showDoneList = showDone;
    _safeNotify();

    if (showDone) {
      try {
        _doneList = await _repository.fetchDoneList();
        _safeNotify();
      } catch (e) {
        _errorMessage = 'Could not refresh Did-Do list: $e';
        _safeNotify();
      }
    }
  }

  Future<bool> createTask(TaskCreateRequest request) async {
    _isBusy = true;
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.createTask(request);
      _statusBanner = 'Added "${request.title}".';
      await _refreshSilent();
      return true;
    } catch (e) {
      _errorMessage = 'Could not add task: $e';
      _safeNotify();
      return false;
    } finally {
      _isBusy = false;
      _safeNotify();
    }
  }

  Future<void> completeTask(TaskItem task) async {
    _isBusy = true;
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.completeTask(task.id);
      _statusBanner = 'Nice win! "${task.title}" moved to your Did-Do list.';
      await _refreshSilent();
    } catch (e) {
      _errorMessage = 'Could not complete task: $e';
    } finally {
      _isBusy = false;
      _safeNotify();
    }
  }

  Future<void> toggleTop3(TaskItem task) async {
    _isBusy = true;
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.updateTask(
        task.id,
        TaskUpdateRequest(isTop3: !task.isTop3),
      );
      await _refreshSilent();
    } catch (e) {
      _errorMessage = 'Could not update priority: $e';
    } finally {
      _isBusy = false;
      _safeNotify();
    }
  }

  Future<void> deleteTask(TaskItem task) async {
    _isBusy = true;
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.deleteTask(task.id);
      await _refreshSilent();
    } catch (e) {
      _errorMessage = 'Could not remove task: $e';
    } finally {
      _isBusy = false;
      _safeNotify();
    }
  }

  Future<void> startFocus({
    TaskItem? task,
    String? customTitle,
    String mode = 'pomodoro',
    int durationMinutes = 25,
    String currentStep = '',
  }) async {
    _isBusy = true;
    _errorMessage = null;
    _safeNotify();

    try {
      final step = currentStep.isNotEmpty
          ? currentStep
          : (task?.firstStep ?? '');
      final title = customTitle ?? task?.title ?? 'Focused Sprint';
      final session = await _repository.startFocusSession(
        FocusSessionStartRequest(
          taskId: task?.id,
          taskTitle: title,
          mode: mode,
          durationMinutes: durationMinutes,
          currentStep: step,
        ),
      );
      final modeLabel = mode == 'body_double' ? 'Body Double' : 'Pomodoro';
      _syncTimerFromSession(
        session,
        announceStart: '$modeLabel session started for $durationMinutes minutes.',
      );
      _statusBanner = mode == 'body_double'
          ? 'Body Double session active — take just Step 1.'
          : 'Focus timer started ($durationMinutes min).';
      await _refreshSilent();
    } catch (e) {
      _errorMessage = 'Could not start focus session: $e';
    } finally {
      _isBusy = false;
      _safeNotify();
    }
  }

  Future<bool> submitCheckin({
    required String note,
    bool stepDone = false,
    String nextStep = '',
  }) async {
    final session = activeSession;
    if (session == null || note.trim().isEmpty) return false;
    _isBusy = true;
    _errorMessage = null;
    _safeNotify();

    try {
      final updated = await _repository.checkinFocusSession(
        session.id,
        FocusSessionCheckinRequest(
          note: note.trim(),
          stepDone: stepDone,
          nextStep: nextStep.trim(),
        ),
      );
      if (_dashboard != null) {
        _dashboard = TodayDashboard(
          date: _dashboard!.date,
          top3: _dashboard!.top3,
          quickWin: _dashboard!.quickWin,
          otherTasks: _dashboard!.otherTasks,
          calendar: _dashboard!.calendar,
          activeSession: updated,
          doneTodayCount: _dashboard!.doneTodayCount,
          pendingApprovalsCount: _dashboard!.pendingApprovalsCount,
        );
      }
      _statusBanner = 'Check-in logged. Keep your pace calm.';
      return true;
    } catch (e) {
      _errorMessage = 'Could not log check-in: $e';
      return false;
    } finally {
      _isBusy = false;
      _safeNotify();
    }
  }

  Future<void> finishSession({
    String outcome = '',
    bool markTaskDone = false,
  }) async {
    final session = activeSession;
    if (session == null) return;
    _isBusy = true;
    _errorMessage = null;
    _safeNotify();

    try {
      await _repository.completeFocusSession(
        session.id,
        FocusSessionCompleteRequest(
          outcome: outcome.trim(),
          markTaskDone: markTaskDone,
        ),
      );
      _stopTicker();
      if (!_disposed) {
        remainingSecondsNotifier.value = 0;
        timerMilestoneNotifier.value = null;
      }
      _statusBanner = markTaskDone
          ? 'Session finished & task celebrated in your Did-Do list!'
          : 'Session wrapped! Logged to your Did-Do list.';
      await _refreshSilent();
    } catch (e) {
      _errorMessage = 'Could not complete focus session: $e';
    } finally {
      _isBusy = false;
      _safeNotify();
    }
  }

  Future<void> _refreshSilent() async {
    final results = await Future.wait<dynamic>([
      _repository.fetchTodayDashboard(),
      _repository.fetchDoneList(),
    ]);
    _dashboard = results[0] as TodayDashboard;
    _doneList = results[1] as DoneList;
    onPendingApprovalsChanged?.call(_dashboard!.pendingApprovalsCount);
    _syncTimerFromSession(_dashboard?.activeSession);
  }

  void _syncTimerFromSession(FocusSession? session, {String? announceStart}) {
    _stopTicker();
    if (_disposed) return;
    if (session == null || !session.isActive) {
      remainingSecondsNotifier.value = 0;
      timerMilestoneNotifier.value = null;
      return;
    }

    final endsAt = DateTime.tryParse(session.endsAt);
    int initialSeconds;
    if (endsAt != null) {
      final diff = endsAt.toUtc().difference(DateTime.now().toUtc()).inSeconds;
      initialSeconds = diff > 0 ? diff : session.durationMinutes * 60;
    } else {
      initialSeconds = session.durationMinutes * 60;
    }
    remainingSecondsNotifier.value = initialSeconds;
    if (announceStart != null) {
      timerMilestoneNotifier.value = announceStart;
    }

    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (_disposed) {
        _stopTicker();
        return;
      }
      final current = remainingSecondsNotifier.value;
      if (current > 1) {
        final next = current - 1;
        remainingSecondsNotifier.value = next;
        if (next == 60) {
          timerMilestoneNotifier.value =
              '1 minute remaining in your focus session.';
        }
      } else {
        remainingSecondsNotifier.value = 0;
        timerMilestoneNotifier.value =
            'Time is up! Wrap up your focus session when ready.';
        _stopTicker();
      }
    });
  }

  void _stopTicker() {
    _ticker?.cancel();
    _ticker = null;
  }

  static String formatClock(int totalSeconds) {
    final clamped = totalSeconds < 0 ? 0 : totalSeconds;
    final mins = (clamped ~/ 60).toString().padLeft(2, '0');
    final secs = (clamped % 60).toString().padLeft(2, '0');
    return '$mins:$secs';
  }

  static String formatNaturalRemaining(int totalSeconds) {
    final clamped = totalSeconds < 0 ? 0 : totalSeconds;
    if (clamped == 0) return 'Time is up';
    final mins = clamped ~/ 60;
    final secs = clamped % 60;
    if (mins == 0) {
      return '$secs second${secs == 1 ? '' : 's'} remaining';
    }
    if (secs == 0) {
      return '$mins minute${mins == 1 ? '' : 's'} remaining';
    }
    return '$mins minute${mins == 1 ? '' : 's'} $secs second${secs == 1 ? '' : 's'} remaining';
  }

  String get formattedRemaining => formatClock(remainingSeconds);

  double progressFor(int remainingSecs) {
    final session = activeSession;
    if (session == null || session.durationMinutes <= 0) return 0.0;
    final total = session.durationMinutes * 60;
    final elapsed = (total - remainingSecs).clamp(0, total);
    return elapsed / total;
  }

  double get timerProgress => progressFor(remainingSeconds);

  @override
  void dispose() {
    _disposed = true;
    _stopTicker();
    remainingSecondsNotifier.dispose();
    timerMilestoneNotifier.dispose();
    super.dispose();
  }
}
