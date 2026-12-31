import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/animated_check_button.dart';
import 'package:focus_os_app/ui/core/widgets/calm_card.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';
import 'package:focus_os_app/ui/core/widgets/time_chip.dart';
import '../view_models/today_view_model.dart';

class TodayScreen extends StatefulWidget {
  const TodayScreen({super.key, required this.viewModel});

  final TodayViewModel viewModel;

  @override
  State<TodayScreen> createState() => _TodayScreenState();
}

class _TodayScreenState extends State<TodayScreen> {
  final TextEditingController _checkinController = TextEditingController();
  final TextEditingController _nextStepController = TextEditingController();
  String? _checkinError;
  bool _briefingExpanded = false;

  @override
  void dispose() {
    _checkinController.dispose();
    _nextStepController.dispose();
    super.dispose();
  }

  Future<void> _openAddTaskDialog() async {
    final titleCtrl = TextEditingController();
    final stepCtrl = TextEditingController();
    final notesCtrl = TextEditingController();
    var estMinutes = 15;
    var bufferMinutes = 5;
    var isTop3 = true;
    var isQuickWin = false;
    String? titleError;

    final created = await showDialog<TaskCreateRequest>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            final total = estMinutes + bufferMinutes;
            return AlertDialog(
              title: Semantics(
                header: true,
                child: const Text('Add a calm task'),
              ),
              content: SingleChildScrollView(
                child: SizedBox(
                  width: 440,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      TextField(
                        controller: titleCtrl,
                        autofocus: true,
                        textInputAction: TextInputAction.next,
                        onChanged: (_) {
                          if (titleError != null) {
                            setModalState(() => titleError = null);
                          }
                        },
                        decoration: InputDecoration(
                          labelText: 'Task title',
                          hintText: 'e.g., Pay electricity bill',
                          errorText: titleError,
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: stepCtrl,
                        textInputAction: TextInputAction.next,
                        decoration: const InputDecoration(
                          labelText: 'Step 1 (tiny starting action)',
                          hintText: 'e.g., Open the bill PDF in inbox',
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: notesCtrl,
                        maxLines: 2,
                        decoration: const InputDecoration(
                          labelText: 'Notes (optional)',
                        ),
                      ),
                      const SizedBox(height: 16),
                      Text(
                        'Realistic duration: ${total}m ($estMinutes + ${bufferMinutes}m buffer)',
                        style: Theme.of(context).textTheme.labelLarge,
                      ),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          for (final preset in const [
                            (label: '2m win', est: 2, buf: 0, quick: true),
                            (label: '15+5m', est: 15, buf: 5, quick: false),
                            (label: '25+10m', est: 25, buf: 10, quick: false),
                            (label: '45+15m', est: 45, buf: 15, quick: false),
                          ])
                            ChoiceChip(
                              label: Text(preset.label),
                              selected:
                                  estMinutes == preset.est &&
                                  bufferMinutes == preset.buf,
                              onSelected: (_) {
                                setModalState(() {
                                  estMinutes = preset.est;
                                  bufferMinutes = preset.buf;
                                  if (preset.quick) {
                                    isQuickWin = true;
                                  }
                                });
                              },
                            ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Top 3 Priority'),
                        subtitle: const Text('Keep today focused on at most 3'),
                        value: isTop3,
                        onChanged: (v) => setModalState(() => isTop3 = v),
                      ),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('2-Minute Quick Win'),
                        subtitle: const Text('Easiest momentum starter'),
                        value: isQuickWin,
                        onChanged: (v) => setModalState(() => isQuickWin = v),
                      ),
                    ],
                  ),
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(dialogContext).pop(),
                  child: const Text('Cancel'),
                ),
                FilledButton(
                  onPressed: () {
                    final title = titleCtrl.text.trim();
                    if (title.isEmpty) {
                      setModalState(
                        () => titleError = 'Please enter a short task title.',
                      );
                      return;
                    }
                    Navigator.of(dialogContext).pop(
                      TaskCreateRequest(
                        title: title,
                        notes: notesCtrl.text.trim(),
                        firstStep: stepCtrl.text.trim(),
                        estMinutes: estMinutes,
                        bufferMinutes: bufferMinutes,
                        isTop3: isTop3,
                        isQuickWin: isQuickWin,
                      ),
                    );
                  },
                  child: const Text('Add Task'),
                ),
              ],
            );
          },
        );
      },
    );

    titleCtrl.dispose();
    stepCtrl.dispose();
    notesCtrl.dispose();

    if (created != null) {
      await widget.viewModel.createTask(created);
    }
  }

  Future<void> _handleCheckin() async {
    final note = _checkinController.text.trim();
    if (note.isEmpty) {
      setState(() {
        _checkinError = 'Enter a quick check-in note first.';
      });
      return;
    }
    setState(() => _checkinError = null);
    final ok = await widget.viewModel.submitCheckin(
      note: note,
      stepDone: true,
      nextStep: _nextStepController.text.trim(),
    );
    if (ok && mounted) {
      _checkinController.clear();
      _nextStepController.clear();
    }
  }

  Future<void> _openFinishSessionDialog(FocusSession session) async {
    final outcomeCtrl = TextEditingController();
    var markTaskDone = session.taskId != null;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return AlertDialog(
              title: Semantics(
                header: true,
                child: const Text('Wrap up focus session'),
              ),
              content: SizedBox(
                width: 400,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    TextField(
                      controller: outcomeCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Session outcome (optional)',
                        hintText: 'e.g., Drafted reply and gathered receipt',
                      ),
                    ),
                    if (session.taskId != null) ...[
                      const SizedBox(height: 12),
                      CheckboxListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Also mark task done'),
                        value: markTaskDone,
                        onChanged: (v) =>
                            setModalState(() => markTaskDone = v ?? false),
                      ),
                    ],
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(dialogContext).pop(false),
                  child: const Text('Keep going'),
                ),
                FilledButton(
                  onPressed: () => Navigator.of(dialogContext).pop(true),
                  child: const Text('Finish Session'),
                ),
              ],
            );
          },
        );
      },
    );

    final outcome = outcomeCtrl.text.trim();
    outcomeCtrl.dispose();

    if (confirmed == true) {
      await widget.viewModel.finishSession(
        outcome: outcome,
        markTaskDone: markTaskDone,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final vm = widget.viewModel;

    return ListenableBuilder(
      listenable: vm,
      builder: (context, _) {
        final dashboard = vm.dashboard;
        final doneList = vm.doneList;
        final tokens = context.focusColors;

        return RefreshIndicator(
          onRefresh: vm.loadAll,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _TodayHeader(
                  dateLabel: dashboard?.date ?? 'Today',
                  doneCount: dashboard?.doneTodayCount ?? doneList?.count ?? 0,
                  showDoneList: vm.showDoneList,
                  onToggleDoneList: vm.setShowDoneList,
                  onAddTask: _openAddTaskDialog,
                  onRefresh: vm.loadAll,
                ),
                if (vm.errorMessage != null) ...[
                  const SizedBox(height: 16),
                  _BannerCard(
                    message: vm.errorMessage!,
                    background: tokens.dangerSurface,
                    accent: tokens.dangerAccent,
                    icon: Icons.error_outline_rounded,
                    onDismiss: vm.clearError,
                  ),
                ],
                if (vm.statusBanner != null) ...[
                  const SizedBox(height: 16),
                  _BannerCard(
                    message: vm.statusBanner!,
                    background: tokens.successSurface,
                    accent: tokens.successAccent,
                    icon: Icons.check_circle_outline_rounded,
                    onDismiss: vm.clearBanner,
                  ),
                ],
                const SizedBox(height: 20),
                if (vm.isLoading && dashboard == null)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 64),
                    child: Center(
                      child: CalmLoadingIndicator(
                        label: 'Loading today dashboard',
                      ),
                    ),
                  )
                else if (vm.showDoneList)
                  _DidDoListSection(
                    doneList: doneList,
                    onBackToFocus: () => vm.setShowDoneList(false),
                  )
                else
                  _FocusCockpitBody(
                    viewModel: vm,
                    dashboard: dashboard,
                    checkinController: _checkinController,
                    nextStepController: _nextStepController,
                    checkinError: _checkinError,
                    onCheckinChanged: () {
                      if (_checkinError != null) {
                        setState(() => _checkinError = null);
                      }
                    },
                    onSubmitCheckin: _handleCheckin,
                    onFinishSession: _openFinishSessionDialog,
                    onAddTask: _openAddTaskDialog,
                    morningBriefing: vm.morningBriefing,
                    briefingExpanded: _briefingExpanded,
                    isRefreshingBriefing: vm.isRefreshingBriefing,
                    onToggleBriefingExpanded: () => setState(
                      () => _briefingExpanded = !_briefingExpanded,
                    ),
                    onRefreshBriefing: vm.refreshMorningBriefing,
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _TodayHeader extends StatelessWidget {
  const _TodayHeader({
    required this.dateLabel,
    required this.doneCount,
    required this.showDoneList,
    required this.onToggleDoneList,
    required this.onAddTask,
    required this.onRefresh,
  });

  final String dateLabel;
  final int doneCount;
  final bool showDoneList;
  final ValueChanged<bool> onToggleDoneList;
  final VoidCallback onAddTask;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final tokens = context.focusColors;

    return Column(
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
                    showDoneList ? 'Did-Do Wins' : 'Today Cockpit',
                    style: textTheme.headlineMedium,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  showDoneList
                      ? '$dateLabel · Victory over guilt — only what you finished'
                      : '$dateLabel · One gentle step at a time',
                  style: textTheme.bodySmall?.copyWith(color: tokens.mutedText),
                ),
              ],
            ),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                SegmentedButton<bool>(
                  showSelectedIcon: false,
                  segments: [
                    const ButtonSegment<bool>(
                      value: false,
                      icon: Icon(Icons.center_focus_strong_rounded, size: 18),
                      label: Text('Focus'),
                    ),
                    ButtonSegment<bool>(
                      value: true,
                      icon: const Icon(Icons.emoji_events_outlined, size: 18),
                      label: Text('Did-Do ($doneCount)'),
                    ),
                  ],
                  selected: {showDoneList},
                  onSelectionChanged: (values) {
                    if (values.isNotEmpty) {
                      onToggleDoneList(values.first);
                    }
                  },
                ),
                if (!showDoneList) ...[
                  OutlinedButton.icon(
                    onPressed: () => context.go('/documents'),
                    icon: const Icon(Icons.document_scanner_outlined, size: 18),
                    label: const Text('Scan Letter'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => context.go('/ebay'),
                    icon: const Icon(Icons.local_offer_outlined, size: 18),
                    label: const Text('Sell Item'),
                  ),
                  FilledButton.icon(
                    onPressed: onAddTask,
                    icon: const Icon(Icons.add_rounded, size: 18),
                    label: const Text('Add Task'),
                  ),
                ],
                IconButton(
                  tooltip: 'Refresh dashboard',
                  onPressed: onRefresh,
                  icon: const Icon(Icons.refresh_rounded),
                ),
              ],
            ),
          ],
        ),
      ],
    );
  }
}

class _BannerCard extends StatelessWidget {
  const _BannerCard({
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

class _FocusCockpitBody extends StatelessWidget {
  const _FocusCockpitBody({
    required this.viewModel,
    required this.dashboard,
    required this.checkinController,
    required this.nextStepController,
    required this.checkinError,
    required this.onCheckinChanged,
    required this.onSubmitCheckin,
    required this.onFinishSession,
    required this.onAddTask,
    required this.morningBriefing,
    required this.briefingExpanded,
    required this.isRefreshingBriefing,
    required this.onToggleBriefingExpanded,
    required this.onRefreshBriefing,
  });

  final TodayViewModel viewModel;
  final TodayDashboard? dashboard;
  final TextEditingController checkinController;
  final TextEditingController nextStepController;
  final String? checkinError;
  final VoidCallback onCheckinChanged;
  final VoidCallback onSubmitCheckin;
  final Future<void> Function(FocusSession session) onFinishSession;
  final VoidCallback onAddTask;
  final BriefingItem? morningBriefing;
  final bool briefingExpanded;
  final bool isRefreshingBriefing;
  final VoidCallback onToggleBriefingExpanded;
  final VoidCallback onRefreshBriefing;

  @override
  Widget build(BuildContext context) {
    final activeSession = dashboard?.activeSession;
    final quickWin = dashboard?.quickWin;
    final top3 = (dashboard?.top3 ?? const <TaskItem>[]).take(3).toList();
    final otherTasks = dashboard?.otherTasks ?? const <TaskItem>[];
    final calendar = dashboard?.calendar ?? const <CalendarEvent>[];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (morningBriefing != null) ...[
          _MorningBriefingBanner(
            briefing: morningBriefing!,
            expanded: briefingExpanded,
            isRefreshing: isRefreshingBriefing,
            onToggleExpanded: onToggleBriefingExpanded,
            onRefresh: onRefreshBriefing,
          ),
          const SizedBox(height: 16),
        ],
        if (activeSession != null && activeSession.isActive) ...[
          _ActiveTimerCard(
            session: activeSession,
            viewModel: viewModel,
            isBusy: viewModel.isBusy,
            checkinController: checkinController,
            nextStepController: nextStepController,
            checkinError: checkinError,
            onCheckinChanged: onCheckinChanged,
            onSubmitCheckin: onSubmitCheckin,
            onFinish: () => onFinishSession(activeSession),
          ),
          const SizedBox(height: 20),
        ] else ...[
          _QuickTimerLauncher(
            isBusy: viewModel.isBusy,
            onStartPomodoro: () => viewModel.startFocus(
              customTitle: top3.isNotEmpty ? top3.first.title : 'Focus Sprint',
              task: top3.isNotEmpty ? top3.first : null,
              mode: 'pomodoro',
              durationMinutes: 25,
            ),
            onStartBodyDouble: () => viewModel.startFocus(
              customTitle: quickWin?.title ?? 'Body Double Check-In',
              task: quickWin,
              mode: 'body_double',
              durationMinutes: 15,
            ),
          ),
          const SizedBox(height: 20),
        ],
        if (quickWin != null) ...[
          _QuickWinHeroCard(
            task: quickWin,
            isBusy: viewModel.isBusy,
            onStartQuickWin: () => viewModel.startFocus(
              task: quickWin,
              mode: 'body_double',
              durationMinutes: quickWin.estMinutes.clamp(2, 10),
            ),
            onComplete: () => viewModel.completeTask(quickWin),
          ),
          const SizedBox(height: 20),
        ],
        LayoutBuilder(
          builder: (context, constraints) {
            final isWide = constraints.maxWidth >= 760;
            final prioritiesColumn = FocusTraversalGroup(
              child: _Top3Section(
                top3: top3,
                otherTasks: otherTasks,
                isBusy: viewModel.isBusy,
                onComplete: viewModel.completeTask,
                onFocus: (task) => viewModel.startFocus(
                  task: task,
                  mode: 'pomodoro',
                  durationMinutes: task.estMinutes.clamp(5, 45),
                ),
                onToggleTop3: viewModel.toggleTop3,
                onAddTask: onAddTask,
              ),
            );
            final timelineColumn = FocusTraversalGroup(
              child: _CalendarTimelineSection(events: calendar),
            );

            if (isWide) {
              return Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(flex: 3, child: prioritiesColumn),
                  const SizedBox(width: 20),
                  Expanded(flex: 2, child: timelineColumn),
                ],
              );
            }

            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                prioritiesColumn,
                const SizedBox(height: 20),
                timelineColumn,
              ],
            );
          },
        ),
      ],
    );
  }
}

class _MorningBriefingBanner extends StatelessWidget {
  const _MorningBriefingBanner({
    required this.briefing,
    required this.expanded,
    required this.isRefreshing,
    required this.onToggleExpanded,
    required this.onRefresh,
  });

  final BriefingItem briefing;
  final bool expanded;
  final bool isRefreshing;
  final VoidCallback onToggleExpanded;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final primary = Theme.of(context).colorScheme.primary;

    return CalmCard(
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
      borderColor: tokens.subtleBorder,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(
                child: Padding(
                  padding: const EdgeInsets.only(top: 2),
                  child: Icon(
                    Icons.wb_twilight_rounded,
                    size: 20,
                    color: primary,
                  ),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Semantics(
                      header: true,
                      child: Text(
                        'Morning Briefing',
                        style: textTheme.labelLarge?.copyWith(
                          color: primary,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(briefing.headline, style: textTheme.titleSmall),
                  ],
                ),
              ),
              IconButton(
                tooltip: expanded
                    ? 'Collapse morning briefing'
                    : 'Expand morning briefing',
                onPressed: onToggleExpanded,
                icon: Icon(
                  expanded
                      ? Icons.expand_less_rounded
                      : Icons.expand_more_rounded,
                ),
              ),
            ],
          ),
          if (expanded) ...[
            const SizedBox(height: 10),
            const Divider(),
            const SizedBox(height: 10),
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
            SelectableText(briefing.markdown, style: textTheme.bodyMedium),
            const SizedBox(height: 12),
            Wrap(
              spacing: 10,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                OutlinedButton.icon(
                  onPressed: isRefreshing ? null : onRefresh,
                  icon: isRefreshing
                      ? const CalmLoadingIndicator(
                          label: 'Refreshing morning briefing',
                          compact: true,
                        )
                      : const Icon(Icons.refresh_rounded, size: 18),
                  label: Semantics(
                    label: 'Refresh Morning Briefing',
                    excludeSemantics: true,
                    child: Text(
                      isRefreshing ? 'Refreshing…' : 'Refresh Briefing',
                    ),
                  ),
                ),
                if (briefing.vaultPath != null &&
                    briefing.vaultPath!.isNotEmpty)
                  Chip(
                    avatar: const ExcludeSemantics(
                      child: Icon(Icons.description_outlined, size: 16),
                    ),
                    label: Text(briefing.vaultPath!),
                    visualDensity: VisualDensity.compact,
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _QuickTimerLauncher extends StatelessWidget {
  const _QuickTimerLauncher({
    required this.isBusy,
    required this.onStartPomodoro,
    required this.onStartBodyDouble,
  });

  final bool isBusy;
  final VoidCallback onStartPomodoro;
  final VoidCallback onStartBodyDouble;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final header = Row(
      children: [
        ExcludeSemantics(
          child: Icon(
            Icons.timer_outlined,
            color: Theme.of(context).colorScheme.primary,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                header: true,
                child: Text(
                  'Focus Timer',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ),
              Text(
                'Start a gentle Pomodoro or Body-Double check-in',
                style: Theme.of(
                  context,
                ).textTheme.bodySmall?.copyWith(color: tokens.mutedText),
              ),
            ],
          ),
        ),
      ],
    );
    final actions = Wrap(
      spacing: 10,
      runSpacing: 8,
      children: [
        FilledButton.icon(
          onPressed: isBusy ? null : onStartPomodoro,
          icon: const Icon(Icons.play_arrow_rounded, size: 18),
          label: const Text('Pomodoro 25m'),
        ),
        OutlinedButton.icon(
          onPressed: isBusy ? null : onStartBodyDouble,
          icon: const Icon(Icons.people_outline_rounded, size: 18),
          label: const Text('Body Double 15m'),
        ),
      ],
    );

    return CalmCard(
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
      child: LayoutBuilder(
        builder: (context, constraints) {
          final textScale = MediaQuery.textScalerOf(context).scale(14) / 14.0;
          if (constraints.maxWidth >= 660 && textScale <= 1.35) {
            return Row(
              children: [
                Expanded(child: header),
                const SizedBox(width: 16),
                actions,
              ],
            );
          }
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              header,
              const SizedBox(height: 12),
              actions,
            ],
          );
        },
      ),
    );
  }
}

class _ActiveTimerCard extends StatelessWidget {
  const _ActiveTimerCard({
    required this.session,
    required this.viewModel,
    required this.isBusy,
    required this.checkinController,
    required this.nextStepController,
    required this.checkinError,
    required this.onCheckinChanged,
    required this.onSubmitCheckin,
    required this.onFinish,
  });

  final FocusSession session;
  final TodayViewModel viewModel;
  final bool isBusy;
  final TextEditingController checkinController;
  final TextEditingController nextStepController;
  final String? checkinError;
  final VoidCallback onCheckinChanged;
  final VoidCallback onSubmitCheckin;
  final VoidCallback onFinish;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final tokens = context.focusColors;
    final modeLabel = session.isBodyDouble ? 'Body Double' : 'Pomodoro';

    return CalmCard(
      backgroundColor: tokens.successSurface,
      borderColor: tokens.successAccent,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ValueListenableBuilder<String?>(
            valueListenable: viewModel.timerMilestoneNotifier,
            builder: (context, milestone, _) {
              if (milestone == null || milestone.isEmpty) {
                return const SizedBox.shrink();
              }
              return Semantics(
                container: true,
                liveRegion: true,
                child: Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Row(
                    children: [
                      ExcludeSemantics(
                        child: Icon(
                          Icons.notifications_active_outlined,
                          size: 16,
                          color: tokens.successAccent,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          milestone,
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(
                                color: scheme.onSurface,
                                fontWeight: FontWeight.w600,
                              ),
                        ),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
          ValueListenableBuilder<int>(
            valueListenable: viewModel.remainingSecondsNotifier,
            builder: (context, remainingSecs, _) {
              final clock = TodayViewModel.formatClock(remainingSecs);
              final naturalRemaining = TodayViewModel.formatNaturalRemaining(
                remainingSecs,
              );
              final progress = viewModel.progressFor(remainingSecs);

              return Wrap(
                spacing: 16,
                runSpacing: 12,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      ExcludeSemantics(
                        child: SizedBox(
                          width: 44,
                          height: 44,
                          child: CircularProgressIndicator(
                            value: progress.clamp(0.05, 1.0),
                            strokeWidth: 5,
                            backgroundColor: tokens.controlBorder,
                            color: tokens.successAccent,
                          ),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Text(
                        clock,
                        semanticsLabel: naturalRemaining,
                        style: Theme.of(context).textTheme.headlineSmall
                            ?.copyWith(
                              fontWeight: FontWeight.w700,
                              fontFeatures: const [
                                FontFeature.tabularFigures(),
                              ],
                            ),
                      ),
                    ],
                  ),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 4,
                        ),
                        decoration: BoxDecoration(
                          color: scheme.primaryContainer,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          '$modeLabel · ${session.durationMinutes}m active',
                          style: Theme.of(context).textTheme.labelMedium
                              ?.copyWith(
                                color: scheme.onPrimaryContainer,
                                fontWeight: FontWeight.w600,
                              ),
                        ),
                      ),
                      const SizedBox(height: 6),
                      Semantics(
                        header: true,
                        child: Text(
                          session.taskTitle.isNotEmpty
                              ? session.taskTitle
                              : 'Focused Sprint',
                          style: Theme.of(context).textTheme.titleLarge,
                        ),
                      ),
                      if (session.currentStep.isNotEmpty) ...[
                        const SizedBox(height: 4),
                        Text(
                          'Current step: ${session.currentStep}',
                          style: Theme.of(context).textTheme.bodyMedium
                              ?.copyWith(color: tokens.mutedText),
                        ),
                      ],
                    ],
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: isBusy ? null : onFinish,
            icon: const Icon(Icons.flag_rounded, size: 18),
            label: const Text('Finish'),
          ),
          const SizedBox(height: 16),
          const Divider(),
          const SizedBox(height: 14),
          LayoutBuilder(
            builder: (context, constraints) {
              final narrow = constraints.maxWidth < 560;
              final checkinField = TextField(
                controller: checkinController,
                textInputAction: TextInputAction.next,
                onChanged: (_) => onCheckinChanged(),
                decoration: InputDecoration(
                  labelText: 'Check-in note',
                  hintText: 'e.g., opened doc',
                  errorText: checkinError,
                ),
              );
              final nextStepField = TextField(
                controller: nextStepController,
                textInputAction: TextInputAction.done,
                onSubmitted: (_) => onSubmitCheckin(),
                decoration: const InputDecoration(
                  labelText: 'Next tiny step (optional)',
                  hintText: 'e.g., write first bullet',
                ),
              );
              final submitBtn = OutlinedButton.icon(
                onPressed: isBusy ? null : onSubmitCheckin,
                icon: const Icon(Icons.arrow_forward_rounded, size: 18),
                label: Semantics(
                  label: 'Log check-in and move to next step',
                  excludeSemantics: true,
                  child: const Text('Done → next step'),
                ),
              );

              if (narrow) {
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    checkinField,
                    const SizedBox(height: 10),
                    nextStepField,
                    const SizedBox(height: 10),
                    Align(alignment: Alignment.centerLeft, child: submitBtn),
                  ],
                );
              }

              return Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(child: checkinField),
                  const SizedBox(width: 10),
                  Expanded(child: nextStepField),
                  const SizedBox(width: 10),
                  submitBtn,
                ],
              );
            },
          ),
          if (session.checkins.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                for (final checkin in session.checkins.take(4))
                  Chip(
                    avatar: ExcludeSemantics(
                      child: Icon(
                        Icons.check_rounded,
                        size: 16,
                        color: tokens.successAccent,
                      ),
                    ),
                    label: Text(checkin.note),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _QuickWinHeroCard extends StatelessWidget {
  const _QuickWinHeroCard({
    required this.task,
    required this.isBusy,
    required this.onStartQuickWin,
    required this.onComplete,
  });

  final TaskItem task;
  final bool isBusy;
  final VoidCallback onStartQuickWin;
  final VoidCallback onComplete;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return CalmCard(
      backgroundColor: tokens.quickWinSurface,
      borderColor: tokens.quickWinBorder,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 10,
            runSpacing: 8,
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  ExcludeSemantics(
                    child: Icon(
                      Icons.bolt_rounded,
                      color: tokens.quickWinAccent,
                      size: 20,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Flexible(
                    child: Semantics(
                      header: true,
                      child: Text(
                        '2-MINUTE QUICK WIN',
                        style: textTheme.labelLarge?.copyWith(
                          color: tokens.quickWinAccent,
                          fontWeight: FontWeight.w700,
                          letterSpacing: 0.7,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
              TimeChip(
                estMinutes: task.estMinutes,
                bufferMinutes: task.bufferMinutes,
                highlight: true,
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AnimatedCheckButton(
                checked: task.isDone,
                onPressed: isBusy ? null : onComplete,
                semanticLabel: 'Complete quick win ${task.title}',
                accentColor: tokens.quickWinAccent,
                checkColor: tokens.quickWinOnAccent,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(task.title, style: textTheme.headlineSmall),
                    if (task.firstStep.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Text(
                        'Step 1: ${task.firstStep}',
                        style: textTheme.bodyLarge?.copyWith(
                          color: tokens.mutedText,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: tokens.quickWinAccent,
                  foregroundColor: tokens.quickWinOnAccent,
                ),
                onPressed: isBusy ? null : onStartQuickWin,
                icon: const Icon(Icons.play_arrow_rounded, size: 20),
                label: const Text('Start 2-Min Win'),
              ),
              OutlinedButton.icon(
                onPressed: isBusy ? null : onComplete,
                icon: const Icon(Icons.check_rounded, size: 18),
                label: Semantics(
                  label: 'Mark ${task.title} done',
                  excludeSemantics: true,
                  child: const Text('Mark Done'),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _Top3Section extends StatelessWidget {
  const _Top3Section({
    required this.top3,
    required this.otherTasks,
    required this.isBusy,
    required this.onComplete,
    required this.onFocus,
    required this.onToggleTop3,
    required this.onAddTask,
  });

  final List<TaskItem> top3;
  final List<TaskItem> otherTasks;
  final bool isBusy;
  final ValueChanged<TaskItem> onComplete;
  final ValueChanged<TaskItem> onFocus;
  final ValueChanged<TaskItem> onToggleTop3;
  final VoidCallback onAddTask;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 6,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Semantics(
              header: true,
              child: Text('Top 3 Priorities', style: textTheme.titleLarge),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                color: tokens.elevatedSurface,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: tokens.controlBorder),
              ),
              child: Text(
                '${top3.length}/3',
                semanticsLabel: '${top3.length} of 3 priorities',
                style: textTheme.labelMedium?.copyWith(color: tokens.mutedText),
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        if (top3.isEmpty)
          CalmCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Your Top 3 deck is clear.',
                  style: textTheme.titleMedium,
                ),
                const SizedBox(height: 6),
                Text(
                  'Add up to 3 meaningful tasks or run a quick Brain Dump to auto-triage your day.',
                  style: textTheme.bodySmall,
                ),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: onAddTask,
                  icon: const Icon(Icons.add_rounded, size: 18),
                  label: const Text('Add a Priority'),
                ),
              ],
            ),
          )
        else
          Column(
            children: [
              for (var i = 0; i < top3.length; i++) ...[
                _PriorityTaskCard(
                  index: i + 1,
                  task: top3[i],
                  isBusy: isBusy,
                  onComplete: () => onComplete(top3[i]),
                  onFocus: () => onFocus(top3[i]),
                ),
                if (i < top3.length - 1) const SizedBox(height: 12),
              ],
            ],
          ),
        if (otherTasks.isNotEmpty) ...[
          const SizedBox(height: 18),
          CalmCard(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
            child: ExpansionTile(
              tilePadding: EdgeInsets.zero,
              shape: const Border(),
              title: Text(
                'Parked for later (${otherTasks.length})',
                style: textTheme.titleSmall?.copyWith(color: tokens.mutedText),
              ),
              subtitle: Text(
                'Out of sight until you have headspace',
                style: textTheme.bodySmall,
              ),
              children: [
                for (final task in otherTasks)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            AnimatedCheckButton(
                              checked: task.isDone,
                              onPressed: isBusy ? null : () => onComplete(task),
                              semanticLabel: 'Complete ${task.title}',
                            ),
                            const SizedBox(width: 6),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(task.title, style: textTheme.titleSmall),
                                  if (task.firstStep.isNotEmpty)
                                    Text(
                                      'Step 1: ${task.firstStep}',
                                      style: textTheme.bodySmall,
                                    ),
                                  const SizedBox(height: 4),
                                  TextButton(
                                    onPressed: isBusy
                                        ? null
                                        : () => onToggleTop3(task),
                                    child: Semantics(
                                      label: 'Move ${task.title} to Top 3',
                                      excludeSemantics: true,
                                      child: const Text('Move to Top 3'),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}

class _PriorityTaskCard extends StatelessWidget {
  const _PriorityTaskCard({
    required this.index,
    required this.task,
    required this.isBusy,
    required this.onComplete,
    required this.onFocus,
  });

  final int index;
  final TaskItem task;
  final bool isBusy;
  final VoidCallback onComplete;
  final VoidCallback onFocus;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final tokens = context.focusColors;

    return CalmCard(
      padding: const EdgeInsets.all(16),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          AnimatedCheckButton(
            checked: task.isDone,
            onPressed: isBusy ? null : onComplete,
            semanticLabel: 'Complete task ${task.title}',
          ),
          const SizedBox(width: 6),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  task.title,
                  style: textTheme.titleMedium?.copyWith(fontSize: 16),
                ),
                if (task.firstStep.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Text(
                    'Step 1: ${task.firstStep}',
                    style: textTheme.bodyMedium?.copyWith(
                      color: tokens.mutedText,
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                Wrap(
                  spacing: 10,
                  runSpacing: 8,
                  alignment: WrapAlignment.spaceBetween,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    TimeChip(
                      estMinutes: task.estMinutes,
                      bufferMinutes: task.bufferMinutes,
                    ),
                    OutlinedButton.icon(
                      onPressed: isBusy ? null : onFocus,
                      icon: const Icon(Icons.play_arrow_rounded, size: 18),
                      label: Semantics(
                        label: 'Focus on ${task.title}',
                        excludeSemantics: true,
                        child: const Text('Focus'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _CalendarTimelineSection extends StatelessWidget {
  const _CalendarTimelineSection({required this.events});

  final List<CalendarEvent> events;

  String _formatClock(String iso) {
    final parsed = DateTime.tryParse(iso);
    if (parsed == null) return iso;
    final local = parsed.toLocal();
    final hh = local.hour.toString().padLeft(2, '0');
    final mm = local.minute.toString().padLeft(2, '0');
    return '$hh:$mm';
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final tokens = context.focusColors;
    final primary = Theme.of(context).colorScheme.primary;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          header: true,
          child: Text('Visual Timeline', style: textTheme.titleLarge),
        ),
        const SizedBox(height: 12),
        CalmCard(
          child: events.isEmpty
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        ExcludeSemantics(
                          child: Icon(
                            Icons.calendar_today_rounded,
                            size: 18,
                            color: tokens.mutedText,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            'Wide-open calendar',
                            style: textTheme.titleMedium,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'No time-blocked events synced for today yet. Great space for deep work.',
                      style: textTheme.bodySmall,
                    ),
                  ],
                )
              : Column(
                  children: [
                    for (var i = 0; i < events.length; i++) ...[
                      MergeSemantics(
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            ConstrainedBox(
                              constraints: const BoxConstraints(minWidth: 56),
                              child: Text(
                                events[i].allDay
                                    ? 'All day'
                                    : _formatClock(events[i].startAt),
                                style: textTheme.labelMedium?.copyWith(
                                  color: tokens.mutedText,
                                  fontFeatures: const [
                                    FontFeature.tabularFigures(),
                                  ],
                                ),
                              ),
                            ),
                            const SizedBox(width: 8),
                            ExcludeSemantics(
                              child: Column(
                                children: [
                                  Container(
                                    width: 10,
                                    height: 10,
                                    margin: const EdgeInsets.only(top: 4),
                                    decoration: BoxDecoration(
                                      color: primary,
                                      shape: BoxShape.circle,
                                    ),
                                  ),
                                  if (i < events.length - 1)
                                    Container(
                                      width: 2,
                                      height: 36,
                                      color: tokens.subtleBorder,
                                    ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Padding(
                                padding: const EdgeInsets.only(bottom: 14),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      events[i].title,
                                      style: textTheme.titleSmall,
                                    ),
                                    if (!events[i].allDay)
                                      Text(
                                        '${_formatClock(events[i].startAt)} – ${_formatClock(events[i].endAt)}'
                                        '${events[i].location.isNotEmpty ? ' · ${events[i].location}' : ''}',
                                        style: textTheme.bodySmall,
                                      )
                                    else if (events[i].location.isNotEmpty)
                                      Text(
                                        events[i].location,
                                        style: textTheme.bodySmall,
                                      ),
                                  ],
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ],
                ),
        ),
      ],
    );
  }
}

class _DidDoListSection extends StatelessWidget {
  const _DidDoListSection({
    required this.doneList,
    required this.onBackToFocus,
  });

  final DoneList? doneList;
  final VoidCallback onBackToFocus;

  IconData _iconForKind(String kind) {
    switch (kind) {
      case 'focus_session':
        return Icons.timer_rounded;
      case 'calendar':
        return Icons.event_available_rounded;
      case 'note':
        return Icons.description_outlined;
      default:
        return Icons.check_circle_rounded;
    }
  }

  String _labelForKind(String kind) {
    switch (kind) {
      case 'focus_session':
        return 'Focus Session';
      case 'calendar':
        return 'Event';
      case 'note':
        return 'Vault Note';
      default:
        return 'Completed Task';
    }
  }

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final items = doneList?.items ?? const <DoneItem>[];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        CalmCard(
          backgroundColor: tokens.successSurface,
          borderColor: tokens.successAccent,
          child: Row(
            children: [
              ExcludeSemantics(
                child: Icon(
                  Icons.celebration_rounded,
                  color: tokens.successAccent,
                  size: 28,
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Semantics(
                      header: true,
                      child: Text(
                        items.isEmpty
                            ? 'Ready for your first win today'
                            : '${items.length} real win${items.length == 1 ? '' : 's'} logged today',
                        style: textTheme.titleLarge,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Zero unfinished to-dos appear here — only proof of what you moved forward.',
                      style: textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        if (items.isEmpty)
          CalmCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Nothing on your Did-Do list yet.',
                  style: textTheme.titleMedium,
                ),
                const SizedBox(height: 6),
                Text(
                  'Knock out a single 2-minute Quick Win to start momentum.',
                  style: textTheme.bodySmall,
                ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: onBackToFocus,
                  child: const Text('Back to Focus'),
                ),
              ],
            ),
          )
        else
          Column(
            children: [
              for (var i = 0; i < items.length; i++) ...[
                MergeSemantics(
                  child: CalmCard(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            ExcludeSemantics(
                              child: Icon(
                                _iconForKind(items[i].kind),
                                color: tokens.successAccent,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    items[i].title,
                                    style: textTheme.titleMedium,
                                  ),
                                  if (items[i].detail.isNotEmpty) ...[
                                    const SizedBox(height: 4),
                                    Text(
                                      items[i].detail,
                                      style: textTheme.bodySmall,
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Chip(
                          label: Text(_labelForKind(items[i].kind)),
                          visualDensity: VisualDensity.compact,
                        ),
                      ],
                    ),
                  ),
                ),
                if (i < items.length - 1) const SizedBox(height: 10),
              ],
            ],
          ),
      ],
    );
  }
}
