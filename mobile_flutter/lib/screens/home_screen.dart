import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../services/api_service.dart';
import 'mood_board_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final TextEditingController _queryCtrl = TextEditingController(
    text: 'I need a dress for a date night at a hotel',
  );
  final ApiService _api = ApiService();

  String _gender = 'Women';
  double _budget = 4000;
  String? _selectedColor;
  bool _loading = false;

  static const _quickVibes = [
    (
      'Beach Day',
      'I want a relaxed beach-day outfit with shorts, sandals, and sun accessories'
    ),
    ('Hotel Date Night', 'I need a classy outfit for a date night at a hotel'),
    ('Gym / Sports', 'I need an outfit for a gym workout'),
    ('Office Interview', 'Smart formal look for an office interview'),
    ('College Casual', 'Trendy everyday outfit for college campus'),
    ('Wedding / Ethnic', 'Traditional Indian festive look for a wedding'),
    ('Party Night', 'Bold stylish outfit for a rooftop party night'),
  ];

  static const _colors = [
    'Black',
    'White',
    'Navy Blue',
    'Beige',
    'Maroon',
    'Olive',
    'Brown',
    'Pink',
  ];

  @override
  void initState() {
    super.initState();
    _loadSavedServerUrl();
  }

  @override
  void dispose() {
    _queryCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadSavedServerUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString('vibefit_server_url');
    if (!mounted) return;
    if (saved != null && saved.isNotEmpty) {
      setState(() => _api.baseUrl = saved);
    }
  }

  Future<void> _editServerUrl() async {
    final ctrl = TextEditingController(text: _api.baseUrl);
    final result = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Backend Server URL'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              '• Android Emulator: http://10.0.2.2:8000\n• Real Phone (same Wi-Fi): http://<Mac-IP>:8000',
              style: TextStyle(fontSize: 12),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: ctrl,
              decoration: const InputDecoration(
                border: OutlineInputBorder(),
                labelText: 'API Base URL',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
              onPressed: () => Navigator.pop(ctx, ctrl.text.trim()),
              child: const Text('Save')),
        ],
      ),
    );
    ctrl.dispose();
    if (result != null && result.isNotEmpty) {
      final prefs = await SharedPreferences.getInstance();
      if (!mounted) return;
      await prefs.setString('vibefit_server_url', result);
      setState(() => _api.baseUrl = result);
    }
  }

  Future<void> _generate() async {
    final query = _queryCtrl.text.trim();
    if (query.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please type what outfit you need.')),
      );
      return;
    }
    setState(() => _loading = true);
    try {
      final resp = await _api.recommend(
        query: query,
        gender: _gender,
        budgetInr: _budget.round(),
        preferredColor: _selectedColor,
      );
      if (!mounted) return;
      setState(() => _loading = false);
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => MoodBoardScreen(response: resp, api: _api),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Could not reach backend (${_api.baseUrl}): $e'),
          duration: const Duration(seconds: 5),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF3EFEA),
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        title: const Text(
          'VibeFit AI',
          style: TextStyle(fontWeight: FontWeight.w900, letterSpacing: -0.3),
        ),
        actions: [
          IconButton(
            onPressed: _editServerUrl,
            tooltip: 'Backend Server Settings',
            icon: const Icon(Icons.settings_outlined),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Hero header
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [Color(0xFF1F1635), Color(0xFF5D2F6A)],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(24),
                  ),
                  child: const Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Style a Complete Look\nAcross Stores',
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 24,
                          fontWeight: FontWeight.w900,
                          height: 1.15,
                        ),
                      ),
                      SizedBox(height: 8),
                      Text(
                        'Best-matched outfits from Myntra, Flipkart & Amazon — swap any single piece with AI.',
                        style: TextStyle(color: Colors.white70, fontSize: 13.5),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 22),

                // Gender selector (fixes NLP ambiguity cleanly!)
                const Text('Shopping For',
                    style:
                        TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                const SizedBox(height: 10),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(
                        value: 'Women',
                        label: Text('Women'),
                        icon: Icon(Icons.female)),
                    ButtonSegment(
                        value: 'Men',
                        label: Text('Men'),
                        icon: Icon(Icons.male)),
                  ],
                  selected: {_gender},
                  onSelectionChanged: (s) => setState(() => _gender = s.first),
                ),
                const SizedBox(height: 20),

                // Natural language prompt
                const Text('Describe Your Occasion & Vibe',
                    style:
                        TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                const SizedBox(height: 10),
                TextField(
                  controller: _queryCtrl,
                  maxLines: 3,
                  decoration: InputDecoration(
                    filled: true,
                    fillColor: Colors.white,
                    hintText: 'e.g. I need a dress for a date night at a hotel',
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(18),
                      borderSide: BorderSide(color: Colors.grey.shade200),
                    ),
                    enabledBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(18),
                      borderSide: BorderSide(color: Colors.grey.shade200),
                    ),
                  ),
                ),
                const SizedBox(height: 12),

                // Quick vibe chips
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: _quickVibes.map((pair) {
                    return ActionChip(
                      label:
                          Text(pair.$1, style: const TextStyle(fontSize: 12)),
                      backgroundColor: Colors.white,
                      onPressed: () =>
                          setState(() => _queryCtrl.text = pair.$2),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 22),

                // Budget slider
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Max Outfit Budget',
                        style: TextStyle(
                            fontWeight: FontWeight.w800, fontSize: 15)),
                    Text(
                      '₹${_budget.round()}',
                      style: const TextStyle(
                        fontWeight: FontWeight.w900,
                        fontSize: 18,
                        color: Color(0xFF42275A),
                      ),
                    ),
                  ],
                ),
                Slider(
                  value: _budget,
                  min: 1000,
                  max: 15000,
                  divisions: 28,
                  activeColor: const Color(0xFF42275A),
                  onChanged: (v) => setState(() => _budget = v),
                ),
                const SizedBox(height: 12),

                // Optional color preference
                const Text('Preferred Color (Optional)',
                    style:
                        TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: _colors.map((c) {
                    final sel = _selectedColor == c;
                    return FilterChip(
                      selected: sel,
                      label: Text(c, style: const TextStyle(fontSize: 12)),
                      onSelected: (v) =>
                          setState(() => _selectedColor = v ? c : null),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 28),

                // Generate CTA
                SizedBox(
                  width: double.infinity,
                  height: 54,
                  child: FilledButton.icon(
                    onPressed: _loading ? null : _generate,
                    style: FilledButton.styleFrom(
                      backgroundColor: const Color(0xFF1F1635),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(16),
                      ),
                    ),
                    icon: _loading
                        ? const SizedBox(
                            width: 20,
                            height: 20,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.auto_awesome),
                    label: Text(
                      _loading
                          ? 'Styling Outfits...'
                          : 'Generate 3 Mood Boards',
                      style: const TextStyle(
                          fontSize: 16, fontWeight: FontWeight.w800),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
