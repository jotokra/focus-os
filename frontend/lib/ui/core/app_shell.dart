import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'theme.dart';

/// Adaptive navigation shell: NavigationRail on >= 840px, bottom NavigationBar on mobile.
class AppShell extends StatelessWidget {
  const AppShell({
    super.key,
    required this.navigationShell,
    required this.themeMode,
    required this.onToggleTheme,
    required this.onOpenServerSettings,
    required this.pendingApprovalsCount,
  });

  final StatefulNavigationShell navigationShell;
  final ThemeMode themeMode;
  final VoidCallback onToggleTheme;
  final VoidCallback onOpenServerSettings;
  final int pendingApprovalsCount;

  void _onSelectBranch(int index) {
    navigationShell.goBranch(
      index,
      initialLocation: index == navigationShell.currentIndex,
    );
  }

  Widget _approvalsIcon({required bool selected}) {
    final icon = Icon(
      selected ? Icons.verified_user_rounded : Icons.verified_user_outlined,
    );
    if (pendingApprovalsCount <= 0) return icon;
    return Semantics(
      label: '$pendingApprovalsCount pending approvals',
      excludeSemantics: true,
      child: Badge.count(count: pendingApprovalsCount, child: icon),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark =
        themeMode == ThemeMode.dark ||
        (themeMode == ThemeMode.system &&
            Theme.of(context).brightness == Brightness.dark);
    final themeTooltip = isDark
        ? 'Switch to warm light theme'
        : 'Switch to calm dark theme';

    return LayoutBuilder(
      builder: (context, constraints) {
        final textScale = MediaQuery.textScalerOf(context).scale(14) / 14.0;
        final isDesktop = constraints.maxWidth >= FocusTheme.desktopBreakpoint;
        final isExtended = constraints.maxWidth >= 1120 && textScale <= 1.35;

        if (isDesktop) {
          return Scaffold(
            body: SafeArea(
              child: Row(
                children: [
                  FocusTraversalGroup(
                    child: NavigationRail(
                      selectedIndex: navigationShell.currentIndex,
                      onDestinationSelected: _onSelectBranch,
                      extended: isExtended,
                      minWidth: textScale > 1.5 ? 96 : 72,
                      labelType: isExtended
                          ? NavigationRailLabelType.none
                          : NavigationRailLabelType.all,
                      leading: Padding(
                        padding: const EdgeInsets.symmetric(
                          vertical: 16,
                          horizontal: 12,
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Container(
                              width: 36,
                              height: 36,
                              decoration: BoxDecoration(
                                color: Theme.of(
                                  context,
                                ).colorScheme.primaryContainer,
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: Icon(
                                Icons.spa_rounded,
                                color: Theme.of(
                                  context,
                                ).colorScheme.onPrimaryContainer,
                                size: 20,
                              ),
                            ),
                            if (isExtended) ...[
                              const SizedBox(width: 10),
                              Text(
                                'Focus OS',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                            ],
                          ],
                        ),
                      ),
                      trailing: Expanded(
                        child: Align(
                          alignment: Alignment.bottomCenter,
                          child: Padding(
                            padding: const EdgeInsets.only(bottom: 16),
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  tooltip: 'Server connection settings',
                                  onPressed: onOpenServerSettings,
                                  icon: const Icon(Icons.tune_outlined),
                                ),
                                const SizedBox(height: 4),
                                IconButton(
                                  tooltip: themeTooltip,
                                  onPressed: onToggleTheme,
                                  icon: Icon(
                                    isDark
                                        ? Icons.light_mode_outlined
                                        : Icons.dark_mode_outlined,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                      destinations: [
                        const NavigationRailDestination(
                          icon: Icon(Icons.wb_sunny_outlined),
                          selectedIcon: Icon(Icons.wb_sunny_rounded),
                          label: Text('Today'),
                        ),
                        const NavigationRailDestination(
                          icon: Icon(Icons.bolt_outlined),
                          selectedIcon: Icon(Icons.bolt_rounded),
                          label: Text('Dump'),
                        ),
                        const NavigationRailDestination(
                          icon: Icon(Icons.auto_stories_outlined),
                          selectedIcon: Icon(Icons.auto_stories_rounded),
                          label: Text('Vault'),
                        ),
                        const NavigationRailDestination(
                          icon: Icon(Icons.auto_awesome_outlined),
                          selectedIcon: Icon(Icons.auto_awesome),
                          label: Text('Rituals'),
                        ),
                        NavigationRailDestination(
                          icon: _approvalsIcon(selected: false),
                          selectedIcon: _approvalsIcon(selected: true),
                          label: const Text('Approvals'),
                        ),
                      ],
                    ),
                  ),
                  const VerticalDivider(width: 1),
                  Expanded(
                    child: FocusTraversalGroup(
                      child: Align(
                        alignment: Alignment.topCenter,
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(
                            maxWidth: FocusTheme.maxContentWidth,
                          ),
                          child: navigationShell,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          );
        }

        return Scaffold(
          appBar: AppBar(
            title: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  Icons.spa_rounded,
                  size: 20,
                  color: Theme.of(context).colorScheme.primary,
                ),
                const SizedBox(width: 8),
                const Flexible(
                  child: Text('Focus OS', overflow: TextOverflow.ellipsis),
                ),
              ],
            ),
            actions: [
              IconButton(
                tooltip: 'Server connection settings',
                onPressed: onOpenServerSettings,
                icon: const Icon(Icons.tune_outlined),
              ),
              IconButton(
                tooltip: themeTooltip,
                onPressed: onToggleTheme,
                icon: Icon(
                  isDark
                      ? Icons.light_mode_outlined
                      : Icons.dark_mode_outlined,
                ),
              ),
            ],
          ),
          body: SafeArea(
            child: FocusTraversalGroup(child: navigationShell),
          ),
          bottomNavigationBar: FocusTraversalGroup(
            child: NavigationBar(
              selectedIndex: navigationShell.currentIndex,
              onDestinationSelected: _onSelectBranch,
              destinations: [
                const NavigationDestination(
                  icon: Icon(Icons.wb_sunny_outlined),
                  selectedIcon: Icon(Icons.wb_sunny_rounded),
                  label: 'Today',
                ),
                const NavigationDestination(
                  icon: Icon(Icons.bolt_outlined),
                  selectedIcon: Icon(Icons.bolt_rounded),
                  label: 'Dump',
                ),
                const NavigationDestination(
                  icon: Icon(Icons.auto_stories_outlined),
                  selectedIcon: Icon(Icons.auto_stories_rounded),
                  label: 'Vault',
                ),
                const NavigationDestination(
                  icon: Icon(Icons.auto_awesome_outlined),
                  selectedIcon: Icon(Icons.auto_awesome),
                  label: 'Rituals',
                ),
                NavigationDestination(
                  icon: _approvalsIcon(selected: false),
                  selectedIcon: _approvalsIcon(selected: true),
                  label: 'Approvals',
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
