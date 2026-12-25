import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'home_screen.dart';

class AppEntryScreen extends StatefulWidget {
  const AppEntryScreen({super.key});

  @override
  State<AppEntryScreen> createState() => _AppEntryScreenState();
}

class _AppEntryScreenState extends State<AppEntryScreen> {
  late Future<bool> _welcomeSeen;

  @override
  void initState() {
    super.initState();
    _welcomeSeen = _loadWelcomeSeen();
  }

  Future<bool> _loadWelcomeSeen() async {
    final preferences = await SharedPreferences.getInstance();
    return preferences.getBool('vibefit_welcome_seen') ?? false;
  }

  Future<void> _continueToHome() async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setBool('vibefit_welcome_seen', true);
    if (!mounted) return;
    setState(() {
      _welcomeSeen = Future.value(true);
    });
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<bool>(
      future: _welcomeSeen,
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          return _WelcomeLoadError(
            error: snapshot.error!,
            onRetry: () => setState(() => _welcomeSeen = _loadWelcomeSeen()),
          );
        }
        if (!snapshot.hasData) {
          return const _WelcomeLoadingScreen();
        }
        if (snapshot.data!) {
          return const HomeScreen();
        }
        return WelcomeScreen(onContinue: _continueToHome);
      },
    );
  }
}

class WelcomeScreen extends StatefulWidget {
  final Future<void> Function() onContinue;

  const WelcomeScreen({super.key, required this.onContinue});

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen> {
  bool _loading = false;
  String? _error;

  Future<void> _continue() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      await widget.onContinue();
    } catch (error) {
      if (mounted) {
        setState(() => _error = 'Could not save your preference: $error');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    const wine = Color(0xFF6D2045);
    const marigold = Color(0xFFF2A93B);
    const cream = Color(0xFFFAF7F2);

    return Scaffold(
      backgroundColor: cream,
      bottomNavigationBar: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(24, 8, 24, 16),
              child: SizedBox(
                width: double.infinity,
                height: 56,
                child: FilledButton.icon(
                  onPressed: _loading ? null : _continue,
                  icon: _loading
                      ? const SizedBox.square(
                          dimension: 18,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: Colors.white,
                          ),
                        )
                      : const Icon(Icons.arrow_forward_rounded),
                  label: Text(
                    _loading ? 'Getting things ready…' : 'Build my look',
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  style: FilledButton.styleFrom(
                    backgroundColor: wine,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(18),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        width: 44,
                        height: 44,
                        decoration: const BoxDecoration(
                          color: wine,
                          shape: BoxShape.circle,
                        ),
                        child: const Icon(
                          Icons.auto_awesome,
                          color: marigold,
                        ),
                      ),
                      const SizedBox(width: 12),
                      const Text(
                        'VibeFit',
                        style: TextStyle(
                          color: wine,
                          fontSize: 20,
                          fontWeight: FontWeight.w900,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 32),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(28),
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        colors: [wine, Color(0xFF8A365E)],
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                      ),
                      borderRadius: BorderRadius.circular(30),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Container(
                          width: 74,
                          height: 74,
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.14),
                            shape: BoxShape.circle,
                          ),
                          child: const Icon(
                            Icons.checkroom_rounded,
                            color: marigold,
                            size: 38,
                          ),
                        ),
                        const SizedBox(height: 28),
                        const Text(
                          'Your plans.\nYour style.',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 36,
                            height: 1.08,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                        const SizedBox(height: 12),
                        Text(
                          'Tell VibeFit where you’re going. Get complete outfit ideas matched to your style and budget.',
                          style: TextStyle(
                            color: Colors.white.withValues(alpha: 0.86),
                            fontSize: 15,
                            height: 1.45,
                          ),
                        ),
                        const SizedBox(height: 24),
                        const Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            _WelcomeTag(label: 'Occasion-aware'),
                            _WelcomeTag(label: 'Budget-friendly'),
                            _WelcomeTag(label: 'Shop across stores'),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),
                  const Text(
                    'Build a look that feels like you.',
                    style: TextStyle(
                      color: wine,
                      fontSize: 21,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Choose an occasion, set a budget, and fine-tune your look with AI-powered swaps.',
                    style: TextStyle(
                      color: Colors.brown.shade700,
                      fontSize: 14,
                      height: 1.45,
                    ),
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 12),
                    Text(
                      _error!,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _WelcomeTag extends StatelessWidget {
  final String label;

  const _WelcomeTag({required this.label});

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: Colors.white.withValues(alpha: 0.22)),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
        child: Text(
          label,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 11,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}

class _WelcomeLoadingScreen extends StatelessWidget {
  const _WelcomeLoadingScreen();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      backgroundColor: Color(0xFFFAF7F2),
      body: Center(
        child: CircularProgressIndicator(color: Color(0xFF6D2045)),
      ),
    );
  }
}

class _WelcomeLoadError extends StatelessWidget {
  final Object error;
  final VoidCallback onRetry;

  const _WelcomeLoadError({required this.error, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFFAF7F2),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.error_outline, size: 40),
              const SizedBox(height: 12),
              const Text('VibeFit could not load your welcome state.'),
              const SizedBox(height: 6),
              Text('$error', textAlign: TextAlign.center),
              const SizedBox(height: 16),
              FilledButton(onPressed: onRetry, child: const Text('Try again')),
            ],
          ),
        ),
      ),
    );
  }
}
