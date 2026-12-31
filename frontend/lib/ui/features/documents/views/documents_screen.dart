import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/calm_card.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';
import '../view_models/documents_view_model.dart';

class DocumentsScreen extends StatefulWidget {
  const DocumentsScreen({
    super.key,
    required this.viewModel,
    required this.onStartTwoMinFocus,
  });

  final DocumentsViewModel viewModel;
  final Future<void> Function(DocumentItem doc) onStartTwoMinFocus;

  @override
  State<DocumentsScreen> createState() => _DocumentsScreenState();
}

class _DocumentsScreenState extends State<DocumentsScreen> {
  final TextEditingController _titleHintController = TextEditingController();

  @override
  void dispose() {
    _titleHintController.dispose();
    super.dispose();
  }

  Future<void> _handleIngest() async {
    final created = await widget.viewModel.ingest(
      titleHint: _titleHintController.text,
    );
    if (created != null && mounted) {
      _titleHintController.clear();
    }
  }

  @override
  Widget build(BuildContext context) {
    final vm = widget.viewModel;
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return ListenableBuilder(
      listenable: vm,
      builder: (context, _) {
        final docs = vm.filteredDocuments;
        final filterCats = vm.availableFilterCategories;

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
                        Semantics(
                          header: true,
                          child: Text(
                            'Documents & Scary Letters',
                            style: textTheme.headlineMedium,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Turn letter photos into clean searchable PDFs with plain-English summaries and a 2-minute Step 1.',
                          style: textTheme.bodySmall?.copyWith(
                            color: tokens.mutedText,
                          ),
                        ),
                      ],
                    ),
                    IconButton(
                      tooltip: 'Refresh scanned documents',
                      onPressed: vm.load,
                      icon: const Icon(Icons.refresh_rounded),
                    ),
                  ],
                ),
                if (vm.errorMessage != null) ...[
                  const SizedBox(height: 14),
                  _DocumentBanner(
                    message: vm.errorMessage!,
                    background: tokens.dangerSurface,
                    accent: tokens.dangerAccent,
                    icon: Icons.error_outline_rounded,
                    onDismiss: vm.clearError,
                  ),
                ],
                if (vm.statusMessage != null) ...[
                  const SizedBox(height: 14),
                  _DocumentBanner(
                    message: vm.statusMessage!,
                    background: tokens.successSurface,
                    accent: tokens.successAccent,
                    icon: Icons.check_circle_outline_rounded,
                    onDismiss: vm.clearStatus,
                  ),
                ],
                const SizedBox(height: 20),
                FocusTraversalGroup(
                  child: _DropZoneCaptureCard(
                    viewModel: vm,
                    titleHintController: _titleHintController,
                    onIngest: _handleIngest,
                  ),
                ),
                const SizedBox(height: 28),
                FocusTraversalGroup(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Semantics(
                        header: true,
                        child: Text(
                          'Scary-Letter Triage',
                          style: textTheme.titleLarge,
                        ),
                      ),
                      const SizedBox(height: 10),
                      if (filterCats.length > 1) ...[
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            for (final cat in filterCats)
                              ChoiceChip(
                                label: Text(cat),
                                selected: vm.filterCategory == cat,
                                onSelected: (_) => vm.setFilterCategory(cat),
                              ),
                          ],
                        ),
                        const SizedBox(height: 14),
                      ],
                      if (vm.isLoading && vm.documents.isEmpty)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 48),
                          child: Center(
                            child: CalmLoadingIndicator(
                              label: 'Loading scanned documents',
                            ),
                          ),
                        )
                      else if (docs.isEmpty)
                        CalmCard(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'No scanned letters yet.',
                                style: textTheme.titleMedium,
                              ),
                              const SizedBox(height: 6),
                              Text(
                                'Pick photos of a letter above or tap Sync Drop-Zone to process incoming scans.',
                                style: textTheme.bodySmall,
                              ),
                            ],
                          ),
                        )
                      else
                        Column(
                          children: [
                            for (var i = 0; i < docs.length; i++) ...[
                              _DocumentCard(
                                document: docs[i],
                                isBusy: vm.isDocumentBusy(docs[i].id),
                                onStartFocus: () =>
                                    widget.onStartTwoMinFocus(docs[i]),
                                onOpenPdf: () => vm.openPdf(docs[i]),
                                onDelete: () => vm.deleteDocument(docs[i]),
                              ),
                              if (i < docs.length - 1)
                                const SizedBox(height: 14),
                            ],
                          ],
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _DocumentBanner extends StatelessWidget {
  const _DocumentBanner({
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

class _DropZoneCaptureCard extends StatelessWidget {
  const _DropZoneCaptureCard({
    required this.viewModel,
    required this.titleHintController,
    required this.onIngest,
  });

  final DocumentsViewModel viewModel;
  final TextEditingController titleHintController;
  final VoidCallback onIngest;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final tokens = context.focusColors;

    return CalmCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Semantics(
            header: true,
            child: Text('Photo Drop-Zone', style: textTheme.titleLarge),
          ),
          const SizedBox(height: 6),
          Text(
            'Select one or more pages of a letter. Multi-page scans are merged into one searchable PDF.',
            style: textTheme.bodySmall?.copyWith(color: tokens.mutedText),
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              OutlinedButton.icon(
                onPressed: viewModel.isIngesting ? null : viewModel.pickPhotos,
                icon: const Icon(Icons.add_a_photo_outlined, size: 18),
                label: const Text('Pick Letter Photos'),
              ),
              if (viewModel.selectedPhotos.isNotEmpty)
                Text(
                  '${viewModel.selectedPhotos.length} page${viewModel.selectedPhotos.length == 1 ? '' : 's'} queued',
                  style: textTheme.bodySmall,
                ),
            ],
          ),
          if (viewModel.selectedPhotos.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (var i = 0; i < viewModel.selectedPhotos.length; i++)
                  InputChip(
                    avatar: const ExcludeSemantics(
                      child: Icon(Icons.image_outlined, size: 16),
                    ),
                    label: Text(viewModel.selectedPhotos[i].name),
                    deleteButtonTooltipMessage:
                        'Remove ${viewModel.selectedPhotos[i].name}',
                    onDeleted: viewModel.isIngesting
                        ? null
                        : () => viewModel.removeSelectedPhoto(i),
                  ),
              ],
            ),
          ],
          const SizedBox(height: 16),
          TextField(
            controller: titleHintController,
            textInputAction: TextInputAction.done,
            decoration: const InputDecoration(
              labelText: 'Title hint (optional)',
              hintText: 'e.g., Health insurance policy renewal',
            ),
          ),
          const SizedBox(height: 14),
          Text('Category', style: textTheme.labelLarge),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final cat in DocumentsViewModel.categories)
                ChoiceChip(
                  label: Text(cat),
                  selected: viewModel.selectedCategory == cat,
                  onSelected: viewModel.isIngesting
                      ? null
                      : (_) => viewModel.setSelectedCategory(cat),
                ),
            ],
          ),
          const SizedBox(height: 8),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Crisp B&W document scan'),
            subtitle: const Text(
              'Straightens pages and boosts text contrast for clean OCR',
            ),
            value: viewModel.bwMode,
            onChanged: viewModel.isIngesting ? null : viewModel.setBwMode,
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              FilledButton.icon(
                onPressed:
                    (viewModel.isIngesting || viewModel.selectedPhotos.isEmpty)
                    ? null
                    : onIngest,
                icon: viewModel.isIngesting
                    ? const CalmLoadingIndicator(
                        label: 'Processing document photos',
                        compact: true,
                      )
                    : const Icon(Icons.document_scanner_rounded, size: 18),
                label: Text(
                  viewModel.isIngesting ? 'Processing…' : 'Process & File PDF',
                ),
              ),
              OutlinedButton.icon(
                onPressed: viewModel.isSyncing ? null : viewModel.syncInbox,
                icon: viewModel.isSyncing
                    ? const CalmLoadingIndicator(
                        label: 'Syncing drop-zone inbox',
                        compact: true,
                      )
                    : const Icon(Icons.sync_rounded, size: 18),
                label: Text(
                  viewModel.isSyncing ? 'Syncing…' : 'Sync Drop-Zone',
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _DocumentCard extends StatelessWidget {
  const _DocumentCard({
    required this.document,
    required this.isBusy,
    required this.onStartFocus,
    required this.onOpenPdf,
    required this.onDelete,
  });

  final DocumentItem document;
  final bool isBusy;
  final VoidCallback onStartFocus;
  final VoidCallback onOpenPdf;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final confidencePct = (document.confidence.clamp(0.0, 1.0) * 100).round();
    final pageLabel =
        '${document.pageCount} page${document.pageCount == 1 ? '' : 's'}';
    final stepText = document.firstStep.isNotEmpty
        ? document.firstStep
        : 'Open the filed PDF and read the top paragraph.';

    return CalmCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Chip(
                label: Text(document.category),
                visualDensity: VisualDensity.compact,
              ),
              Chip(
                label: Text(pageLabel),
                visualDensity: VisualDensity.compact,
              ),
              Chip(
                label: Text(
                  '$confidencePct% conf',
                  semanticsLabel: '$confidencePct percent confidence',
                ),
                visualDensity: VisualDensity.compact,
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Semantics(
                      header: true,
                      child: Text(document.title, style: textTheme.titleLarge),
                    ),
                    const SizedBox(height: 4),
                    MergeSemantics(
                      child: Text(
                        '${document.sender} · ${document.docDate}',
                        style: textTheme.bodySmall?.copyWith(
                          color: tokens.mutedText,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Delete ${document.title}',
                onPressed: isBusy ? null : onDelete,
                icon: Icon(Icons.delete_outline_rounded, color: tokens.mutedText),
              ),
            ],
          ),
          if (document.summary.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(
              'What this letter is about',
              style: textTheme.labelMedium?.copyWith(color: tokens.mutedText),
            ),
            const SizedBox(height: 4),
            Text(document.summary, style: textTheme.bodyMedium),
          ],
          if (document.actionRequired.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              'Action: ${document.actionRequired}',
              style: textTheme.bodyMedium?.copyWith(
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
          if (document.hasDeadline) ...[
            const SizedBox(height: 12),
            MergeSemantics(
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.symmetric(
                  horizontal: 14,
                  vertical: 10,
                ),
                decoration: BoxDecoration(
                  color: tokens.warningSurface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: tokens.warningAccent),
                ),
                child: Row(
                  children: [
                    ExcludeSemantics(
                      child: Icon(
                        Icons.event_note_rounded,
                        size: 18,
                        color: tokens.warningAccent,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Deadline: ${document.deadline}',
                        style: textTheme.bodyMedium?.copyWith(
                          color: tokens.warningAccent,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
          const SizedBox(height: 12),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: tokens.quickWinSurface,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: tokens.quickWinBorder),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                MergeSemantics(
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      ExcludeSemantics(
                        child: Icon(
                          Icons.bolt_rounded,
                          size: 18,
                          color: tokens.quickWinAccent,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '2-Minute Step 1',
                              style: textTheme.labelLarge?.copyWith(
                                color: tokens.quickWinAccent,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Text(stepText, style: textTheme.bodyMedium),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: tokens.quickWinAccent,
                    foregroundColor: tokens.quickWinOnAccent,
                  ),
                  onPressed: isBusy ? null : onStartFocus,
                  icon: const Icon(Icons.play_arrow_rounded, size: 18),
                  label: Semantics(
                    label: 'Start 2-minute focus on ${document.title}',
                    excludeSemantics: true,
                    child: const Text('Start 2m Focus'),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 10,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              OutlinedButton.icon(
                onPressed: isBusy ? null : onOpenPdf,
                icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
                label: Semantics(
                  label: 'Open PDF for ${document.title}',
                  excludeSemantics: true,
                  child: const Text('Open PDF'),
                ),
              ),
              if (document.vaultPath != null && document.vaultPath!.isNotEmpty)
                Chip(
                  avatar: const ExcludeSemantics(
                    child: Icon(Icons.description_outlined, size: 16),
                  ),
                  label: Text(document.vaultPath!),
                  visualDensity: VisualDensity.compact,
                ),
            ],
          ),
        ],
      ),
    );
  }
}
