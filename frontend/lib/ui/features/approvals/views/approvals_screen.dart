import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/calm_card.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';
import '../view_models/approvals_view_model.dart';

class ApprovalsScreen extends StatefulWidget {
  const ApprovalsScreen({super.key, required this.viewModel});

  final ApprovalsViewModel viewModel;

  @override
  State<ApprovalsScreen> createState() => _ApprovalsScreenState();
}

class _ApprovalsScreenState extends State<ApprovalsScreen> {
  final Map<String, TextEditingController> _noteControllers = {};

  TextEditingController _controllerFor(String id) {
    return _noteControllers.putIfAbsent(id, TextEditingController.new);
  }

  @override
  void dispose() {
    for (final ctrl in _noteControllers.values) {
      ctrl.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final vm = widget.viewModel;
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return ListenableBuilder(
      listenable: vm,
      builder: (context, _) {
        final items = vm.filteredItems;

        return RefreshIndicator(
          onRefresh: vm.load,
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
                        Wrap(
                          spacing: 10,
                          runSpacing: 6,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Semantics(
                              header: true,
                              child: Text(
                                'A4 Approval Gate',
                                style: textTheme.headlineMedium,
                              ),
                            ),
                            if (vm.pendingCount > 0)
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 10,
                                  vertical: 4,
                                ),
                                decoration: BoxDecoration(
                                  color: tokens.warningSurface,
                                  borderRadius: BorderRadius.circular(10),
                                  border: Border.all(
                                    color: tokens.warningAccent,
                                  ),
                                ),
                                child: Text(
                                  '${vm.pendingCount} pending',
                                  style: textTheme.labelMedium?.copyWith(
                                    color: tokens.warningAccent,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Human-in-the-loop safety. No external publish, email, or deletion runs without your tap.',
                          style: textTheme.bodySmall?.copyWith(
                            color: tokens.mutedText,
                          ),
                        ),
                      ],
                    ),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        OutlinedButton.icon(
                          onPressed: () => context.go('/ebay'),
                          icon: const Icon(
                            Icons.local_offer_outlined,
                            size: 18,
                          ),
                          label: const Text('Open eBay Queue'),
                        ),
                        ChoiceChip(
                          label: Text('Pending (${vm.pendingCount})'),
                          selected: vm.filter == 'pending',
                          onSelected: (_) => vm.setFilter('pending'),
                        ),
                        ChoiceChip(
                          label: Text('All (${vm.items.length})'),
                          selected: vm.filter == 'all',
                          onSelected: (_) => vm.setFilter('all'),
                        ),
                      ],
                    ),
                  ],
                ),
                if (vm.statusMessage != null) ...[
                  const SizedBox(height: 14),
                  Semantics(
                    container: true,
                    liveRegion: true,
                    child: CalmCard(
                      backgroundColor: tokens.successSurface,
                      borderColor: tokens.successAccent,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 12,
                      ),
                      child: Row(
                        children: [
                          ExcludeSemantics(
                            child: Icon(
                              Icons.check_circle_outline_rounded,
                              size: 20,
                              color: tokens.successAccent,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              vm.statusMessage!,
                              style: textTheme.bodyMedium,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
                if (vm.errorMessage != null) ...[
                  const SizedBox(height: 14),
                  Semantics(
                    container: true,
                    liveRegion: true,
                    child: CalmCard(
                      backgroundColor: tokens.dangerSurface,
                      borderColor: tokens.dangerAccent,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 12,
                      ),
                      child: Row(
                        children: [
                          ExcludeSemantics(
                            child: Icon(
                              Icons.error_outline_rounded,
                              size: 20,
                              color: tokens.dangerAccent,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              vm.errorMessage!,
                              style: textTheme.bodyMedium,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 20),
                if (vm.isLoading && vm.items.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 48),
                    child: Center(
                      child: CalmLoadingIndicator(
                        label: 'Loading approval queue',
                      ),
                    ),
                  )
                else if (items.isEmpty)
                  _CalmEmptyApprovalsCard(showingPending: vm.filter == 'pending')
                else
                  Column(
                    children: [
                      for (var i = 0; i < items.length; i++) ...[
                        _ApprovalCard(
                          item: items[i],
                          isBusy: vm.isItemBusy(items[i].id),
                          notesController: _controllerFor(items[i].id),
                          onApprove: () => vm.decide(
                            items[i],
                            decision: 'approved',
                            notes: _controllerFor(items[i].id).text,
                          ),
                          onReject: () => vm.decide(
                            items[i],
                            decision: 'rejected',
                            notes: _controllerFor(items[i].id).text,
                          ),
                        ),
                        if (i < items.length - 1) const SizedBox(height: 14),
                      ],
                    ],
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _ApprovalCard extends StatelessWidget {
  const _ApprovalCard({
    required this.item,
    required this.isBusy,
    required this.notesController,
    required this.onApprove,
    required this.onReject,
  });

  final ApprovalItem item;
  final bool isBusy;
  final TextEditingController notesController;
  final VoidCallback onApprove;
  final VoidCallback onReject;

  String _kindLabel(String kind) {
    switch (kind) {
      case 'email_cancel':
        return 'ADHD Tax / Cancel Email';
      case 'document_filing':
        return 'Document Filing';
      case 'ebay_listing':
        return 'eBay Draft';
      default:
        return 'External Action';
    }
  }

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    late final Color statusSurface;
    late final Color statusColor;
    late final IconData statusIcon;
    switch (item.status) {
      case 'approved':
      case 'executed':
        statusSurface = tokens.successSurface;
        statusColor = tokens.successAccent;
        statusIcon = Icons.check_circle_outline_rounded;
      case 'rejected':
        statusSurface = tokens.dangerSurface;
        statusColor = tokens.dangerAccent;
        statusIcon = Icons.cancel_outlined;
      default:
        statusSurface = tokens.warningSurface;
        statusColor = tokens.warningAccent;
        statusIcon = Icons.schedule_rounded;
    }

    return CalmCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Chip(
                label: Text(_kindLabel(item.kind)),
                visualDensity: VisualDensity.compact,
              ),
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 4,
                ),
                decoration: BoxDecoration(
                  color: statusSurface,
                  borderRadius: BorderRadius.circular(8),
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
                      item.status.toUpperCase(),
                      style: textTheme.labelSmall?.copyWith(
                        color: statusColor,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Semantics(
            header: true,
            child: Text(item.title, style: textTheme.titleLarge),
          ),
          if (item.summary.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(item.summary, style: textTheme.bodyMedium),
          ],
          if (item.payload.isNotEmpty) ...[
            const SizedBox(height: 14),
            Container(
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
                  Text(
                    'Action Payload Preview',
                    style: textTheme.labelMedium?.copyWith(
                      color: tokens.mutedText,
                    ),
                  ),
                  const SizedBox(height: 8),
                  for (final entry in item.payload.entries)
                    MergeSemantics(
                      child: Padding(
                        padding: const EdgeInsets.only(bottom: 4),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${entry.key}: ',
                              style: textTheme.bodySmall?.copyWith(
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                            Expanded(
                              child: Text(
                                '${entry.value}',
                                style: textTheme.bodySmall,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ],
          if (item.isPending) ...[
            const SizedBox(height: 14),
            TextField(
              controller: notesController,
              decoration: InputDecoration(
                labelText: 'Decision note for ${item.title} (optional)',
                hintText: 'Add a note for the audit log…',
              ),
            ),
            const SizedBox(height: 14),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                FilledButton.icon(
                  onPressed: isBusy ? null : onApprove,
                  icon: const Icon(Icons.check_rounded, size: 18),
                  label: Semantics(
                    label: 'Approve ${item.title}',
                    excludeSemantics: true,
                    child: const Text('Approve'),
                  ),
                ),
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: tokens.dangerAccent,
                    side: BorderSide(color: tokens.dangerAccent),
                  ),
                  onPressed: isBusy ? null : onReject,
                  icon: const Icon(Icons.close_rounded, size: 18),
                  label: Semantics(
                    label: 'Reject ${item.title}',
                    excludeSemantics: true,
                    child: const Text('Reject'),
                  ),
                ),
              ],
            ),
          ] else if (item.decisionNotes.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(
              'Decision note: ${item.decisionNotes}',
              style: textTheme.bodySmall,
            ),
          ],
        ],
      ),
    );
  }
}

class _CalmEmptyApprovalsCard extends StatelessWidget {
  const _CalmEmptyApprovalsCard({required this.showingPending});

  final bool showingPending;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return CalmCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              ExcludeSemantics(
                child: Icon(
                  Icons.verified_user_outlined,
                  color: tokens.successAccent,
                  size: 26,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Semantics(
                  header: true,
                  child: Text(
                    showingPending
                        ? 'All clear — nothing waiting for approval'
                        : 'No approval cards recorded yet',
                    style: textTheme.titleLarge,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            'When Focus OS prepares an external action, it waits safely here for your 1-tap review:',
            style: textTheme.bodyMedium?.copyWith(color: tokens.mutedText),
          ),
          const SizedBox(height: 12),
          const _ExplainerRow(
            icon: Icons.description_outlined,
            title: 'Documents Drop-Zone',
            subtitle: 'OCR scan summaries, deadlines, and filing paths',
          ),
          const SizedBox(height: 8),
          const _ExplainerRow(
            icon: Icons.local_offer_outlined,
            title: 'eBay Drafts',
            subtitle: 'Polished photos, price comps, and listing publish gate',
          ),
          const SizedBox(height: 8),
          const _ExplainerRow(
            icon: Icons.savings_outlined,
            title: 'ADHD Tax Subscriptions',
            subtitle: 'Cancellation email drafts waiting for your go-ahead',
          ),
        ],
      ),
    );
  }
}

class _ExplainerRow extends StatelessWidget {
  const _ExplainerRow({
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  final IconData icon;
  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return MergeSemantics(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(
            child: Icon(
              icon,
              size: 18,
              color: Theme.of(context).colorScheme.primary,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: textTheme.titleSmall),
                Text(subtitle, style: textTheme.bodySmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
