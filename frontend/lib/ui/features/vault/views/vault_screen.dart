import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/calm_card.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';
import '../view_models/vault_view_model.dart';

class VaultScreen extends StatefulWidget {
  const VaultScreen({super.key, required this.viewModel});

  final VaultViewModel viewModel;

  @override
  State<VaultScreen> createState() => _VaultScreenState();
}

class _VaultScreenState extends State<VaultScreen> {
  final TextEditingController _searchController = TextEditingController();

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _openAppendDialog(VaultNote note) async {
    final headingCtrl = TextEditingController();
    final markdownCtrl = TextEditingController();
    String? markdownError;

    final submitted = await showDialog<bool>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return AlertDialog(
              title: Semantics(
                header: true,
                child: Text('Append to ${note.title}'),
              ),
              content: SingleChildScrollView(
                child: SizedBox(
                  width: 440,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextField(
                        controller: headingCtrl,
                        textInputAction: TextInputAction.next,
                        decoration: const InputDecoration(
                          labelText: 'Heading (optional)',
                          hintText: 'e.g., Follow-up notes',
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: markdownCtrl,
                        minLines: 4,
                        maxLines: 8,
                        autofocus: true,
                        onChanged: (_) {
                          if (markdownError != null) {
                            setModalState(() => markdownError = null);
                          }
                        },
                        decoration: InputDecoration(
                          labelText: 'Markdown to append',
                          hintText: '- Captured quick note…',
                          errorText: markdownError,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(dialogContext).pop(false),
                  child: const Text('Cancel'),
                ),
                FilledButton(
                  onPressed: () {
                    if (markdownCtrl.text.trim().isEmpty) {
                      setModalState(
                        () => markdownError =
                            'Enter some note text before appending.',
                      );
                      return;
                    }
                    Navigator.of(dialogContext).pop(true);
                  },
                  child: const Text('Append'),
                ),
              ],
            );
          },
        );
      },
    );

    final heading = headingCtrl.text.trim();
    final markdown = markdownCtrl.text.trim();
    headingCtrl.dispose();
    markdownCtrl.dispose();

    if (submitted == true && markdown.isNotEmpty) {
      await widget.viewModel.appendToNote(
        relPath: note.relPath,
        markdown: markdown,
        heading: heading.isEmpty ? null : heading,
      );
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
        final response = vm.searchResponse;
        final hits = response?.hits ?? const <VaultSearchHit>[];
        final selectedNote = vm.selectedNote;

        return Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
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
                          '~/Vault/ Brain',
                          semanticsLabel: 'Vault Second Brain',
                          style: textTheme.headlineMedium,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        response != null
                            ? '${response.totalIndexed} notes indexed · Non-destructive Obsidian search'
                            : 'Search your local Obsidian Second Brain',
                        style: textTheme.bodySmall?.copyWith(
                          color: tokens.mutedText,
                        ),
                      ),
                    ],
                  ),
                  Wrap(
                    spacing: 10,
                    runSpacing: 8,
                    children: [
                      OutlinedButton.icon(
                        onPressed: () => context.go('/documents'),
                        icon: const Icon(
                          Icons.picture_as_pdf_outlined,
                          size: 18,
                        ),
                        label: const Text('Scanned PDFs'),
                      ),
                      OutlinedButton.icon(
                        onPressed: vm.isReindexing ? null : vm.reindex,
                        icon: vm.isReindexing
                            ? const CalmLoadingIndicator(
                                label: 'Reindexing vault',
                                compact: true,
                              )
                            : const Icon(Icons.sync_rounded, size: 18),
                        label: Text(
                          vm.isReindexing ? 'Reindexing…' : 'Reindex',
                        ),
                      ),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: 16),
              LayoutBuilder(
                builder: (context, constraints) {
                  final searchField = TextField(
                    controller: _searchController,
                    textInputAction: TextInputAction.search,
                    onSubmitted: vm.search,
                    decoration: const InputDecoration(
                      labelText: 'Search Vault notes',
                      prefixIcon: Icon(Icons.search_rounded),
                      hintText: 'Notes, ideas, daily logs, HowTos…',
                    ),
                  );
                  final searchButton = FilledButton(
                    onPressed: vm.isSearching
                        ? null
                        : () => vm.search(_searchController.text),
                    child: const Text('Search'),
                  );

                  if (constraints.maxWidth < 360) {
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        searchField,
                        const SizedBox(height: 10),
                        Align(
                          alignment: Alignment.centerLeft,
                          child: searchButton,
                        ),
                      ],
                    );
                  }

                  return Row(
                    children: [
                      Expanded(child: searchField),
                      const SizedBox(width: 10),
                      searchButton,
                    ],
                  );
                },
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  for (final entry in const [
                    (id: 'hybrid', label: 'Hybrid'),
                    (id: 'fts', label: 'Exact'),
                    (id: 'semantic', label: 'Semantic'),
                  ])
                    ChoiceChip(
                      label: Text(entry.label),
                      selected: vm.mode == entry.id,
                      onSelected: (_) => vm.setMode(entry.id),
                    ),
                  if (response != null)
                    Semantics(
                      container: true,
                      liveRegion: true,
                      child: Text(
                        '${hits.length} result${hits.length == 1 ? '' : 's'}',
                        style: textTheme.bodySmall?.copyWith(
                          color: tokens.mutedText,
                        ),
                      ),
                    ),
                ],
              ),
              if (vm.statusMessage != null) ...[
                const SizedBox(height: 10),
                Semantics(
                  container: true,
                  liveRegion: true,
                  child: Row(
                    children: [
                      ExcludeSemantics(
                        child: Icon(
                          Icons.check_circle_outline_rounded,
                          size: 18,
                          color: tokens.successAccent,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          vm.statusMessage!,
                          style: textTheme.bodySmall?.copyWith(
                            color: tokens.successAccent,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              if (vm.errorMessage != null) ...[
                const SizedBox(height: 10),
                Semantics(
                  container: true,
                  liveRegion: true,
                  child: Row(
                    children: [
                      ExcludeSemantics(
                        child: Icon(
                          Icons.error_outline_rounded,
                          size: 18,
                          color: tokens.dangerAccent,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          vm.errorMessage!,
                          style: textTheme.bodySmall?.copyWith(
                            color: tokens.dangerAccent,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 16),
              Expanded(
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final isWide = constraints.maxWidth >= 760;

                    final resultsList = FocusTraversalGroup(
                      child: _SearchResultsList(
                        hits: hits,
                        isSearching: vm.isSearching,
                        selectedPath: selectedNote?.relPath,
                        onSelectHit: (hit) => vm.openNote(hit.relPath),
                      ),
                    );

                    final noteReader = FocusTraversalGroup(
                      child: CallbackShortcuts(
                        bindings: {
                          if (!isWide)
                            const SingleActivator(LogicalKeyboardKey.escape):
                                vm.closeNote,
                        },
                        child: _NoteReaderPane(
                          note: selectedNote,
                          isLoading: vm.isLoadingNote,
                          isAppending: vm.isAppending,
                          showBackButton: !isWide,
                          onBack: vm.closeNote,
                          onAppend: selectedNote == null
                              ? null
                              : () => _openAppendDialog(selectedNote),
                        ),
                      ),
                    );

                    if (isWide) {
                      return Row(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Expanded(flex: 5, child: resultsList),
                          const SizedBox(width: 16),
                          Expanded(flex: 7, child: noteReader),
                        ],
                      );
                    }

                    if (selectedNote != null || vm.isLoadingNote) {
                      return noteReader;
                    }
                    return resultsList;
                  },
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _SearchResultsList extends StatelessWidget {
  const _SearchResultsList({
    required this.hits,
    required this.isSearching,
    required this.selectedPath,
    required this.onSelectHit,
  });

  final List<VaultSearchHit> hits;
  final bool isSearching;
  final String? selectedPath;
  final ValueChanged<VaultSearchHit> onSelectHit;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final primary = Theme.of(context).colorScheme.primary;

    if (isSearching && hits.isEmpty) {
      return const Center(
        child: CalmLoadingIndicator(label: 'Searching Vault notes'),
      );
    }

    if (hits.isEmpty) {
      return CalmCard(
        child: Center(
          child: Text(
            'No matching notes found. Try another keyword or tap Reindex.',
            style: textTheme.bodySmall,
            textAlign: TextAlign.center,
          ),
        ),
      );
    }

    return ListView.separated(
      itemCount: hits.length,
      separatorBuilder: (_, _) => const SizedBox(height: 10),
      itemBuilder: (context, index) {
        final hit = hits[index];
        final isSelected = hit.relPath == selectedPath;
        return CalmCard(
          padding: const EdgeInsets.all(16),
          borderColor: isSelected ? primary : tokens.subtleBorder,
          backgroundColor: isSelected
              ? tokens.elevatedSurface
              : tokens.cardSurface,
          selected: isSelected,
          onTap: () => onSelectHit(hit),
          semanticLabel: 'Open note ${hit.title} at ${hit.relPath}',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(
                      hit.title,
                      style: textTheme.titleMedium,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    hit.score.toStringAsFixed(2),
                    semanticsLabel:
                        'Relevance score ${hit.score.toStringAsFixed(2)}',
                    style: textTheme.labelSmall?.copyWith(
                      color: tokens.mutedText,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                hit.relPath,
                style: textTheme.labelSmall?.copyWith(color: primary),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              if (hit.excerpt.isNotEmpty) ...[
                const SizedBox(height: 8),
                Text(
                  hit.excerpt,
                  style: textTheme.bodySmall,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
              if (hit.tags.isNotEmpty) ...[
                const SizedBox(height: 8),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final tag in hit.tags.take(4))
                      Chip(
                        label: Text('#$tag'),
                        visualDensity: VisualDensity.compact,
                      ),
                  ],
                ),
              ],
            ],
          ),
        );
      },
    );
  }
}

class _NoteReaderPane extends StatelessWidget {
  const _NoteReaderPane({
    required this.note,
    required this.isLoading,
    required this.isAppending,
    required this.showBackButton,
    required this.onBack,
    required this.onAppend,
  });

  final VaultNote? note;
  final bool isLoading;
  final bool isAppending;
  final bool showBackButton;
  final VoidCallback onBack;
  final VoidCallback? onAppend;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final tokens = context.focusColors;

    if (isLoading) {
      return const CalmCard(
        child: Center(child: CalmLoadingIndicator(label: 'Loading note')),
      );
    }

    if (note == null) {
      return CalmCard(
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ExcludeSemantics(
                child: Icon(
                  Icons.auto_stories_outlined,
                  size: 36,
                  color: tokens.mutedText,
                ),
              ),
              const SizedBox(height: 12),
              Text('Select a note to read', style: textTheme.titleMedium),
              const SizedBox(height: 4),
              Text(
                'Your Obsidian Markdown notes open cleanly here.',
                style: textTheme.bodySmall,
                textAlign: TextAlign.center,
              ),
            ],
          ),
        ),
      );
    }

    return CalmCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 10,
            runSpacing: 10,
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (showBackButton)
                    IconButton(
                      tooltip: 'Back to search results',
                      onPressed: onBack,
                      icon: const Icon(Icons.arrow_back_rounded),
                    ),
                  Flexible(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Semantics(
                          header: true,
                          child: Text(note!.title, style: textTheme.titleLarge),
                        ),
                        Text(
                          '${note!.relPath} · ${note!.wordCount} words',
                          style: textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              OutlinedButton.icon(
                onPressed: isAppending ? null : onAppend,
                icon: const Icon(Icons.note_add_outlined, size: 18),
                label: const Text('Append Note'),
              ),
            ],
          ),
          if (note!.tags.isNotEmpty) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final tag in note!.tags)
                  Chip(
                    label: Text('#$tag'),
                    visualDensity: VisualDensity.compact,
                  ),
              ],
            ),
          ],
          const SizedBox(height: 14),
          const Divider(),
          const SizedBox(height: 14),
          Expanded(
            child: SingleChildScrollView(
              child: SelectableText(
                note!.content,
                style: textTheme.bodyLarge,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
