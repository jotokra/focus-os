import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/calm_card.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';
import '../view_models/rituals_view_model.dart';

class RitualsScreen extends StatelessWidget {
  const RitualsScreen({super.key, required this.viewModel});

  final RitualsViewModel viewModel;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return ListenableBuilder(
      listenable: viewModel,
      builder: (context, _) {
        return RefreshIndicator(
          onRefresh: viewModel.loadAll,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 12,
                  runSpacing: 12,
                  alignment: WrapAlignment.spaceBetween,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Semantics(
                          header: true,
                          child: Text(
                            'Agentic Rituals',
                            style: textTheme.headlineMedium,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Automated briefings, Did-Do logs, and one-at-a-time subscription triage.',
                          style: textTheme.bodySmall?.copyWith(
                            color: tokens.mutedText,
                          ),
                        ),
                      ],
                    ),
                    IconButton(
                      tooltip: 'Refresh rituals',
                      onPressed: viewModel.loadAll,
                      icon: const Icon(Icons.refresh_rounded),
                    ),
                  ],
                ),
                if (viewModel.errorMessage != null) ...[
                  const SizedBox(height: 14),
                  _RitualBanner(
                    message: viewModel.errorMessage!,
                    background: tokens.dangerSurface,
                    accent: tokens.dangerAccent,
                    icon: Icons.error_outline_rounded,
                    onDismiss: viewModel.clearError,
                  ),
                ],
                if (viewModel.statusMessage != null) ...[
                  const SizedBox(height: 14),
                  _RitualBanner(
                    message: viewModel.statusMessage!,
                    background: tokens.successSurface,
                    accent: tokens.successAccent,
                    icon: Icons.check_circle_outline_rounded,
                    onDismiss: viewModel.clearStatus,
                  ),
                ],
                const SizedBox(height: 20),
                if (viewModel.isLoading && viewModel.schedules.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 48),
                    child: Center(
                      child: CalmLoadingIndicator(
                        label: 'Loading agentic rituals',
                      ),
                    ),
                  )
                else ...[
                  FocusTraversalGroup(
                    child: _SchedulesSection(viewModel: viewModel),
                  ),
                  const SizedBox(height: 28),
                  FocusTraversalGroup(
                    child: _AdhdTaxSection(viewModel: viewModel),
                  ),
                  const SizedBox(height: 28),
                  FocusTraversalGroup(
                    child: _BriefingsAndPushSection(viewModel: viewModel),
                  ),
                ],
              ],
            ),
          ),
        );
      },
    );
  }
}

class _RitualBanner extends StatelessWidget {
  const _RitualBanner({
    required this.message,
    required this.background,
    required this.accent,
    required this.icon,
    required this.onDismiss,
  });

  final String message;
  final Color background;
  final Color accent;
  final IconData icon;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      container: true,
      liveRegion: true,
      child: CalmCard(
        backgroundColor: background,
        borderColor: accent,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
        child: Row(
          children: [
            ExcludeSemantics(child: Icon(icon, color: accent, size: 20)),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                message,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
            IconButton(
              tooltip: 'Dismiss message',
              onPressed: onDismiss,
              icon: Icon(Icons.close_rounded, size: 18, color: accent),
            ),
          ],
        ),
      ),
    );
  }
}

class _SchedulesSection extends StatelessWidget {
  const _SchedulesSection({required this.viewModel});

  final RitualsViewModel viewModel;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final schedules = viewModel.schedules;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          header: true,
          child: Text('Scheduled Rituals', style: textTheme.titleLarge),
        ),
        const SizedBox(height: 12),
        if (schedules.isEmpty)
          CalmCard(
            child: Text(
              'No ritual schedules found yet. Refresh once the backend is connected.',
              style: textTheme.bodySmall,
            ),
          )
        else
          Column(
            children: [
              for (var i = 0; i < schedules.length; i++) ...[
                _ScheduleCard(
                  schedule: schedules[i],
                  latestRun: viewModel.latestRunFor(schedules[i].workflowName),
                  isBusy: viewModel.isWorkflowBusy(schedules[i].workflowName),
                  isRunBusy: (runId) => viewModel.isRunBusy(runId),
                  onToggle: (v) => viewModel.toggleSchedule(schedules[i], v),
                  onRunNow: () => viewModel.runNow(schedules[i]),
                  onRetry: viewModel.retryRun,
                ),
                if (i < schedules.length - 1) const SizedBox(height: 12),
              ],
            ],
          ),
      ],
    );
  }
}

class _ScheduleCard extends StatelessWidget {
  const _ScheduleCard({
    required this.schedule,
    required this.latestRun,
    required this.isBusy,
    required this.isRunBusy,
    required this.onToggle,
    required this.onRunNow,
    required this.onRetry,
  });

  final RitualScheduleItem schedule;
  final WorkflowRunItem? latestRun;
  final bool isBusy;
  final bool Function(String runId) isRunBusy;
  final ValueChanged<bool> onToggle;
  final VoidCallback onRunNow;
  final ValueChanged<WorkflowRunItem> onRetry;

  String _humanCron(String cron) {
    final parts = cron.trim().split(RegExp(r'\s+'));
    if (parts.length != 5) return cron;
    final min = int.tryParse(parts[0]);
    final hour = int.tryParse(parts[1]);
    if (min == null || hour == null) return cron;
    final clock =
        '${hour.toString().padLeft(2, '0')}:${min.toString().padLeft(2, '0')}';
    final dom = parts[2];
    final mon = parts[3];
    final dow = parts[4];
    if (dom == '*' && mon == '*') {
      if (dow == '*') return 'Daily $clock';
      if (dow == '1-5' || dow == 'MON-FRI') return 'Weekdays $clock';
      if (dow == '0' || dow == '7' || dow == 'SUN') return 'Sundays $clock';
    }
    return cron;
  }

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    final status = schedule.lastStatus ?? latestRun?.status;
    late final String statusLabel;
    late final Color statusSurface;
    late final Color statusColor;
    late final IconData statusIcon;

    switch (status) {
      case 'completed':
        statusLabel = 'Completed';
        statusSurface = tokens.successSurface;
        statusColor = tokens.successAccent;
        statusIcon = Icons.check_circle_outline_rounded;
      case 'degraded':
        statusLabel = 'Degraded';
        statusSurface = tokens.warningSurface;
        statusColor = tokens.warningAccent;
        statusIcon = Icons.warning_amber_rounded;
      case 'failed':
        statusLabel = 'Failed';
        statusSurface = tokens.dangerSurface;
        statusColor = tokens.dangerAccent;
        statusIcon = Icons.error_outline_rounded;
      default:
        statusLabel = 'Not run yet';
        statusSurface = tokens.elevatedSurface;
        statusColor = tokens.mutedText;
        statusIcon = Icons.schedule_rounded;
    }

    final showRecovery =
        schedule.lastError.isNotEmpty ||
        (latestRun != null && latestRun!.isFailedOrDegraded);
    final errorSummary = schedule.lastError.isNotEmpty
        ? schedule.lastError
        : (latestRun?.errorDetail ?? '');
    final recoveryHint = latestRun?.recoveryHint ?? '';

    return CalmCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Semantics(
                      header: true,
                      child: Text(
                        schedule.displayName,
                        style: textTheme.titleMedium,
                      ),
                    ),
                    if (schedule.description.isNotEmpty) ...[
                      const SizedBox(height: 4),
                      Text(schedule.description, style: textTheme.bodySmall),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Semantics(
                label: 'Enable ${schedule.displayName}',
                child: Switch(
                  value: schedule.enabled,
                  onChanged: isBusy ? null : onToggle,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Chip(
                avatar: const ExcludeSemantics(
                  child: Icon(Icons.schedule_rounded, size: 16),
                ),
                label: Text(_humanCron(schedule.cronExpr)),
                visualDensity: VisualDensity.compact,
              ),
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 5,
                ),
                decoration: BoxDecoration(
                  color: statusSurface,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: statusColor),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    ExcludeSemantics(
                      child: Icon(statusIcon, size: 14, color: statusColor),
                    ),
                    const SizedBox(width: 5),
                    Text(
                      statusLabel,
                      style: textTheme.labelMedium?.copyWith(
                        color: statusColor,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),
              OutlinedButton.icon(
                onPressed: isBusy ? null : onRunNow,
                icon: isBusy
                    ? const CalmLoadingIndicator(
                        label: 'Running ritual',
                        compact: true,
                      )
                    : const Icon(Icons.play_arrow_rounded, size: 18),
                label: Semantics(
                  label: 'Run ${schedule.displayName} now',
                  excludeSemantics: true,
                  child: Text(isBusy ? 'Running…' : 'Run Now'),
                ),
              ),
            ],
          ),
          if (showRecovery) ...[
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: status == 'failed'
                    ? tokens.dangerSurface
                    : tokens.warningSurface,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(
                  color: status == 'failed'
                      ? tokens.dangerAccent
                      : tokens.warningAccent,
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      ExcludeSemantics(
                        child: Icon(
                          status == 'failed'
                              ? Icons.error_outline_rounded
                              : Icons.warning_amber_rounded,
                          size: 18,
                          color: status == 'failed'
                              ? tokens.dangerAccent
                              : tokens.warningAccent,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (errorSummary.isNotEmpty)
                              Text(errorSummary, style: textTheme.bodyMedium),
                            if (recoveryHint.isNotEmpty) ...[
                              const SizedBox(height: 4),
                              Text(recoveryHint, style: textTheme.bodySmall),
                            ],
                          ],
                        ),
                      ),
                    ],
                  ),
                  if (latestRun != null) ...[
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      onPressed: isRunBusy(latestRun!.id)
                          ? null
                          : () => onRetry(latestRun!),
                      icon: isRunBusy(latestRun!.id)
                          ? const CalmLoadingIndicator(
                              label: 'Retrying ritual',
                              compact: true,
                            )
                          : const Icon(Icons.replay_rounded, size: 18),
                      label: Semantics(
                        label: 'Retry ${schedule.workflowName}',
                        excludeSemantics: true,
                        child: const Text('Retry'),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _AdhdTaxSection extends StatelessWidget {
  const _AdhdTaxSection({required this.viewModel});

  final RitualsViewModel viewModel;

  String _currencySymbol(String currency) {
    switch (currency.toUpperCase()) {
      case 'EUR':
        return '€';
      case 'USD':
        return r'$';
      case 'GBP':
        return '£';
      default:
        return '$currency ';
    }
  }

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final report = viewModel.taxReport ?? const AdhdTaxReport();
    final symbol = _currencySymbol(report.currency);
    final isScanning = viewModel.isWorkflowBusy('adhd_tax_audit');
    final hasDetected = report.findings.any((f) => f.isDetected);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          header: true,
          child: Text('ADHD Tax Audit', style: textTheme.titleLarge),
        ),
        const SizedBox(height: 4),
        Text(
          'Cancel one forgotten subscription at a time. Drafts always pause in A4 Approvals before sending.',
          style: textTheme.bodySmall?.copyWith(color: tokens.mutedText),
        ),
        const SizedBox(height: 12),
        CalmCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: [
                  _MetricTile(
                    label: 'Verified Monthly Bleed',
                    value:
                        '$symbol${report.verifiedMonthlyTotal.toStringAsFixed(2)} / mo',
                    accent: tokens.quickWinAccent,
                    background: tokens.quickWinSurface,
                    border: tokens.quickWinBorder,
                  ),
                  _MetricTile(
                    label: 'Uncertain Items',
                    value: '${report.uncertainCount}',
                    accent: tokens.warningAccent,
                    background: tokens.elevatedSurface,
                    border: tokens.controlBorder,
                  ),
                  _MetricTile(
                    label: 'Queued for A4',
                    value: '${report.pendingCancelCount}',
                    accent: tokens.successAccent,
                    background: tokens.elevatedSurface,
                    border: tokens.controlBorder,
                  ),
                ],
              ),
              const SizedBox(height: 16),
              Wrap(
                spacing: 10,
                runSpacing: 10,
                children: [
                  FilledButton.icon(
                    onPressed: (viewModel.isQueueingCancel || !hasDetected)
                        ? null
                        : viewModel.queueNextCancellation,
                    icon: viewModel.isQueueingCancel
                        ? const CalmLoadingIndicator(
                            label: 'Drafting cancellation',
                            compact: true,
                          )
                        : const Icon(Icons.mark_email_read_outlined, size: 18),
                    label: Semantics(
                      label: 'Draft next cancellation into A4 Approvals',
                      excludeSemantics: true,
                      child: const Text('Draft Next Cancellation → A4'),
                    ),
                  ),
                  OutlinedButton.icon(
                    onPressed: isScanning ? null : viewModel.scanAdhdTaxNow,
                    icon: isScanning
                        ? const CalmLoadingIndicator(
                            label: 'Scanning emails',
                            compact: true,
                          )
                        : const Icon(Icons.search_rounded, size: 18),
                    label: Text(
                      isScanning ? 'Scanning…' : 'Scan Emails Now',
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              if (report.findings.isEmpty)
                Text(
                  'No recurring subscriptions detected yet. Sync emails or tap Scan Emails Now.',
                  style: textTheme.bodySmall,
                )
              else
                Column(
                  children: [
                    for (var i = 0; i < report.findings.length; i++) ...[
                      _SubscriptionRow(
                        finding: report.findings[i],
                        currencySymbol: _currencySymbol(
                          report.findings[i].currency,
                        ),
                        isBusy: viewModel.isFindingBusy(report.findings[i].id),
                        onKeep: () => viewModel.keepFinding(report.findings[i]),
                      ),
                      if (i < report.findings.length - 1)
                        const SizedBox(height: 10),
                    ],
                  ],
                ),
            ],
          ),
        ),
      ],
    );
  }
}

class _MetricTile extends StatelessWidget {
  const _MetricTile({
    required this.label,
    required this.value,
    required this.accent,
    required this.background,
    required this.border,
  });

  final String label;
  final String value;
  final Color accent;
  final Color background;
  final Color border;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return MergeSemantics(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: background,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: border),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(label, style: textTheme.bodySmall),
            const SizedBox(height: 4),
            Text(
              value,
              style: textTheme.titleMedium?.copyWith(
                color: accent,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SubscriptionRow extends StatelessWidget {
  const _SubscriptionRow({
    required this.finding,
    required this.currencySymbol,
    required this.isBusy,
    required this.onKeep,
  });

  final SubscriptionFindingItem finding;
  final String currencySymbol;
  final bool isBusy;
  final VoidCallback onKeep;

  String _statusLabel(String status) {
    switch (status) {
      case 'queued_cancel':
        return 'Queued in A4';
      case 'kept':
        return 'Kept';
      case 'cancelled':
        return 'Cancelled';
      default:
        return 'Detected';
    }
  }

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final priceText = finding.monthlyEstimate != null
        ? '$currencySymbol${finding.monthlyEstimate!.toStringAsFixed(2)} / mo (${finding.cadence})'
        : 'Amount uncertain (${finding.cadence})';

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: tokens.elevatedSurface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: tokens.subtleBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          MergeSemantics(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(finding.vendor, style: textTheme.titleSmall),
                const SizedBox(height: 4),
                Text(priceText, style: textTheme.bodyMedium),
                if (finding.evidenceSubject.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(
                    finding.evidenceSubject,
                    style: textTheme.bodySmall,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Chip(
                label: Text(finding.isVerified ? 'Verified' : 'Uncertain'),
                visualDensity: VisualDensity.compact,
              ),
              Chip(
                label: Text(_statusLabel(finding.status)),
                visualDensity: VisualDensity.compact,
              ),
              if (finding.isDetected)
                OutlinedButton(
                  onPressed: isBusy ? null : onKeep,
                  child: Semantics(
                    label: 'Keep ${finding.vendor}',
                    excludeSemantics: true,
                    child: const Text('Keep'),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _BriefingsAndPushSection extends StatelessWidget {
  const _BriefingsAndPushSection({required this.viewModel});

  final RitualsViewModel viewModel;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final tokens = context.focusColors;
    final briefings = viewModel.briefings;
    final notifyResult = viewModel.lastNotifyResult;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          header: true,
          child: Text('Briefings & Push Nudges', style: textTheme.titleLarge),
        ),
        const SizedBox(height: 12),
        CalmCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(
                spacing: 12,
                runSpacing: 12,
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Mobile Push Nudges',
                        style: textTheme.titleMedium,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Test your ntfy or Telegram channel configured via FOCUS_NTFY_URL in .env.',
                        style: textTheme.bodySmall,
                      ),
                    ],
                  ),
                  OutlinedButton.icon(
                    onPressed: viewModel.isTestingPush
                        ? null
                        : viewModel.sendTestPush,
                    icon: viewModel.isTestingPush
                        ? const CalmLoadingIndicator(
                            label: 'Sending test push',
                            compact: true,
                          )
                        : const Icon(Icons.notifications_outlined, size: 18),
                    label: Text(
                      viewModel.isTestingPush ? 'Sending…' : 'Send Test Push',
                    ),
                  ),
                ],
              ),
              if (notifyResult != null) ...[
                const SizedBox(height: 12),
                Semantics(
                  container: true,
                  liveRegion: true,
                  child: Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: notifyResult.sent
                          ? tokens.successSurface
                          : tokens.warningSurface,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: notifyResult.sent
                            ? tokens.successAccent
                            : tokens.warningAccent,
                      ),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        ExcludeSemantics(
                          child: Icon(
                            notifyResult.sent
                                ? Icons.check_circle_outline_rounded
                                : Icons.info_outline_rounded,
                            size: 18,
                            color: notifyResult.sent
                                ? tokens.successAccent
                                : tokens.warningAccent,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            notifyResult.sent
                                ? 'Delivered via: ${notifyResult.channels.join(", ")}'
                                : (notifyResult.errors.isNotEmpty
                                      ? notifyResult.errors.join(' · ')
                                      : 'Configure FOCUS_NTFY_URL or Telegram keys in .env to enable mobile push nudges.'),
                            style: textTheme.bodySmall?.copyWith(
                              color: Theme.of(context).colorScheme.onSurface,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 14),
        if (briefings.isEmpty)
          CalmCard(
            child: Text(
              'No briefings recorded yet. Tap Run Now on Morning Briefing or Evening Did-Do List above.',
              style: textTheme.bodySmall,
            ),
          )
        else
          Column(
            children: [
              for (var i = 0; i < briefings.length; i++) ...[
                _BriefingHistoryCard(briefing: briefings[i]),
                if (i < briefings.length - 1) const SizedBox(height: 10),
              ],
            ],
          ),
      ],
    );
  }
}

class _BriefingHistoryCard extends StatelessWidget {
  const _BriefingHistoryCard({required this.briefing});

  final BriefingItem briefing;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final kindLabel = briefing.kind == 'evening_done_list'
        ? 'Did-Do Digest'
        : 'Morning Briefing';

    return CalmCard(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      child: ExpansionTile(
        tilePadding: EdgeInsets.zero,
        shape: const Border(),
        title: Text(briefing.headline, style: textTheme.titleSmall),
        subtitle: Text(
          '$kindLabel · ${briefing.date}',
          style: textTheme.bodySmall,
        ),
        children: [
          Align(
            alignment: Alignment.centerLeft,
            child: Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (briefing.degradedNotes.isNotEmpty) ...[
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        for (final note in briefing.degradedNotes)
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 8,
                              vertical: 4,
                            ),
                            decoration: BoxDecoration(
                              color: tokens.warningSurface,
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: tokens.warningAccent),
                            ),
                            child: Text(
                              note,
                              style: textTheme.labelSmall?.copyWith(
                                color: tokens.warningAccent,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 10),
                  ],
                  SelectableText(
                    briefing.markdown,
                    style: textTheme.bodyMedium,
                  ),
                  if (briefing.vaultPath != null &&
                      briefing.vaultPath!.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Chip(
                      avatar: const ExcludeSemantics(
                        child: Icon(Icons.description_outlined, size: 16),
                      ),
                      label: Text(briefing.vaultPath!),
                      visualDensity: VisualDensity.compact,
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
