import 'package:flutter/foundation.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';

/// ViewModel managing Phase 2 Scheduled Rituals, ADHD Tax Audit, Briefings, and Push Nudges.
class RitualsViewModel extends ChangeNotifier {
  RitualsViewModel({
    required this._repository,
    this.onApprovalsChanged,
    this.onBriefingUpdated,
  });

  final FocusRepository _repository;
  final VoidCallback? onApprovalsChanged;
  final VoidCallback? onBriefingUpdated;

  List<RitualScheduleItem> _schedules = const [];
  List<RitualScheduleItem> get schedules => _schedules;

  List<WorkflowRunItem> _recentRuns = const [];
  List<WorkflowRunItem> get recentRuns => _recentRuns;

  List<BriefingItem> _briefings = const [];
  List<BriefingItem> get briefings => _briefings;

  AdhdTaxReport? _taxReport;
  AdhdTaxReport? get taxReport => _taxReport;

  NotifyResultItem? _lastNotifyResult;
  NotifyResultItem? get lastNotifyResult => _lastNotifyResult;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  bool _isQueueingCancel = false;
  bool get isQueueingCancel => _isQueueingCancel;

  bool _isTestingPush = false;
  bool get isTestingPush => _isTestingPush;

  final Set<String> _busyWorkflows = <String>{};
  bool isWorkflowBusy(String workflowName) =>
      _busyWorkflows.contains(workflowName);

  final Set<String> _busyRunIds = <String>{};
  bool isRunBusy(String runId) => _busyRunIds.contains(runId);

  final Set<String> _busyFindingIds = <String>{};
  bool isFindingBusy(String findingId) => _busyFindingIds.contains(findingId);

  String? _statusMessage;
  String? get statusMessage => _statusMessage;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  bool _disposed = false;

  void _safeNotify() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  void clearStatus() {
    _statusMessage = null;
    _safeNotify();
  }

  void clearError() {
    _errorMessage = null;
    _safeNotify();
  }

  WorkflowRunItem? latestRunFor(String workflowName) {
    for (final run in _recentRuns) {
      if (run.workflowName == workflowName) return run;
    }
    return null;
  }

  Future<void> loadAll() async {
    _isLoading = true;
    _errorMessage = null;
    _safeNotify();
    try {
      await _refreshSilent();
    } catch (e) {
      _errorMessage = 'Could not load rituals: $e';
    } finally {
      _isLoading = false;
      _safeNotify();
    }
  }

  Future<void> _refreshSilent() async {
    final results = await Future.wait<dynamic>([
      _repository.fetchRitualSchedules(),
      _repository.fetchRitualRuns(limit: 15),
      _repository.fetchBriefings(limit: 8),
      _repository.fetchAdhdTaxReport(),
    ]);
    _schedules = results[0] as List<RitualScheduleItem>;
    _recentRuns = results[1] as List<WorkflowRunItem>;
    _briefings = results[2] as List<BriefingItem>;
    _taxReport = results[3] as AdhdTaxReport;
  }

  Future<void> toggleSchedule(
    RitualScheduleItem schedule,
    bool enabled,
  ) async {
    _busyWorkflows.add(schedule.workflowName);
    _errorMessage = null;
    _safeNotify();
    try {
      final updated = await _repository.updateRitualSchedule(
        schedule.workflowName,
        RitualScheduleUpdateRequest(enabled: enabled),
      );
      _schedules = _schedules
          .map((s) => s.workflowName == updated.workflowName ? updated : s)
          .toList(growable: false);
      _statusMessage = enabled
          ? 'Enabled ${schedule.displayName}.'
          : 'Paused ${schedule.displayName}.';
    } catch (e) {
      _errorMessage = 'Could not update ${schedule.displayName}: $e';
    } finally {
      _busyWorkflows.remove(schedule.workflowName);
      _safeNotify();
    }
  }

  Future<void> runNow(RitualScheduleItem schedule) async {
    _busyWorkflows.add(schedule.workflowName);
    _errorMessage = null;
    _safeNotify();
    try {
      final run = await _repository.runRitual(schedule.workflowName);
      await _refreshSilent();
      if (run.status == 'failed') {
        _errorMessage = run.errorDetail.isNotEmpty
            ? '${schedule.displayName} failed: ${run.errorDetail}'
            : '${schedule.displayName} failed.';
      } else if (run.status == 'degraded') {
        _statusMessage =
            '${schedule.displayName} finished with partial data — check notes below.';
      } else {
        _statusMessage = '${schedule.displayName} completed cleanly.';
      }
      if (schedule.workflowName == 'morning_briefing') {
        onBriefingUpdated?.call();
      }
      if (schedule.workflowName == 'adhd_tax_audit') {
        onApprovalsChanged?.call();
      }
    } catch (e) {
      _errorMessage = 'Could not run ${schedule.displayName}: $e';
    } finally {
      _busyWorkflows.remove(schedule.workflowName);
      _safeNotify();
    }
  }

  Future<void> scanAdhdTaxNow() async {
    _busyWorkflows.add('adhd_tax_audit');
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.runRitual('adhd_tax_audit');
      await _refreshSilent();
      _statusMessage = 'Scanned synced emails for recurring subscriptions.';
    } catch (e) {
      _errorMessage = 'Subscription scan failed: $e';
    } finally {
      _busyWorkflows.remove('adhd_tax_audit');
      _safeNotify();
    }
  }

  Future<void> retryRun(WorkflowRunItem run) async {
    _busyRunIds.add(run.id);
    _errorMessage = null;
    _safeNotify();
    try {
      final retried = await _repository.retryRitualRun(run.id);
      await _refreshSilent();
      _statusMessage = retried.status == 'completed'
          ? 'Retry succeeded for ${run.workflowName}.'
          : 'Retry finished with status: ${retried.status}.';
      if (run.workflowName == 'morning_briefing') {
        onBriefingUpdated?.call();
      }
    } catch (e) {
      _errorMessage = 'Retry failed: $e';
    } finally {
      _busyRunIds.remove(run.id);
      _safeNotify();
    }
  }

  Future<void> queueNextCancellation() async {
    _isQueueingCancel = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final approval = await _repository.queueNextAdhdTaxCancellation();
      await _refreshSilent();
      if (approval != null) {
        onApprovalsChanged?.call();
        _statusMessage =
            'Queued "${approval.title}" in A4 Approvals for your 1-tap review.';
      } else {
        _statusMessage =
            'No unqueued subscriptions remaining — you are all caught up.';
      }
    } catch (e) {
      _errorMessage = 'Could not draft cancellation: $e';
    } finally {
      _isQueueingCancel = false;
      _safeNotify();
    }
  }

  Future<void> keepFinding(SubscriptionFindingItem finding) async {
    _busyFindingIds.add(finding.id);
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.keepSubscription(finding.id);
      await _refreshSilent();
      _statusMessage = 'Marked ${finding.vendor} as kept.';
    } catch (e) {
      _errorMessage = 'Could not update ${finding.vendor}: $e';
    } finally {
      _busyFindingIds.remove(finding.id);
      _safeNotify();
    }
  }

  Future<void> sendTestPush() async {
    _isTestingPush = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final result = await _repository.sendTestNotification();
      _lastNotifyResult = result;
      if (result.sent && result.channels.isNotEmpty) {
        _statusMessage =
            'Test nudge delivered via ${result.channels.join(", ")}.';
      } else if (result.errors.isNotEmpty) {
        _errorMessage = result.errors.join(' · ');
      } else {
        _statusMessage =
            'No push channel configured yet. Set FOCUS_NTFY_URL or Telegram credentials in .env to enable mobile nudges.';
      }
    } catch (e) {
      _errorMessage = 'Test notification failed: $e';
    } finally {
      _isTestingPush = false;
      _safeNotify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
