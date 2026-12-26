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

  static const _wine = Color(0xFF6D2045);
  static const _marigold = Color(0xFFF2A93B);
  static const _cream = Color(0xFFFAF7F2);

  static const _quickVibes = [
    (
      'Beach',
      Icons.beach_access,
      Color(0xFF1F7A8C),
      'I want a relaxed beach-day outfit with shorts, sandals, and sun accessories'
    ),
    (
      'Office',
      Icons.work_outline,
      Color(0xFF26415E),
      'Smart formal look for an office interview'
    ),
    (
      'Temple',
      Icons.temple_hindu,
      Color(0xFFC96A12),
      'Traditional Indian outfit for a temple puja'
    ),
    (
      'Gym',
      Icons.fitness_center,
      Color(0xFF2F6B57),
      'I need an outfit for a gym workout'
    ),
    (
      'Party',
      Icons.celebration,
      Color(0xFF8E1F45),
      'Bold stylish outfit for a rooftop party night'
    ),
    (
      'Hotel',
      Icons.hotel,
      Color(0xFF5B3A8E),
      'I need a classy outfit for a date night at a hotel'
    ),
    (
      'College',
      Icons.school,
      Color(0xFF4C78A8),
      'Trendy everyday outfit for college campus'
    ),
    (
      'Wedding',
      Icons.favorite,
      Color(0xFFB83550),
      'Traditional Indian festive look for a wedding'
    ),
  ];

  static const _colors = {
    'Black': Color(0xFF1F1A17),
    'White': Color(0xFFFFFFFF),
    'Navy Blue': Color(0xFF26415E),
    'Beige': Color(0xFFE4D3B5),
    'Maroon': Color(0xFF7B1E2B),
    'Olive': Color(0xFF6B6B2A),
    'Brown': Color(0xFF7A4E2D),
    'Pink': Color(0xFFF29BB2),
  };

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
      try {
        setState(() => _api.baseUrl = ApiService.normalizeBaseUrl(saved));
      } on FormatException catch (error) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Saved backend URL is invalid: $error')),
        );
      }
    }
  }

  Future<void> _editServerUrl() async {
    final ctrl = TextEditingController(text: _api.baseUrl);
    final result = await showDialog<String>(
      context: context,
      builder: (ctx) {
        var testing = false;
        String? connectionMessage;
        var connectionOk = false;
        return StatefulBuilder(
          builder: (ctx, setDialogState) => AlertDialog(
            title: const Text('Backend connection'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Chrome: http://localhost:8000\nAndroid emulator: http://10.0.2.2:8000\nPhone: http://<Mac-IP>:8000',
                  style: TextStyle(fontSize: 12, height: 1.4),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: ctrl,
                  keyboardType: TextInputType.url,
                  decoration: const InputDecoration(
                    border: OutlineInputBorder(),
                    labelText: 'API base URL',
                    hintText: 'http://localhost:8000',
                  ),
                ),
                const SizedBox(height: 8),
                if (connectionMessage != null)
                  Text(
                    connectionMessage!,
                    style: TextStyle(
                      color: connectionOk
                          ? Colors.green.shade800
                          : Theme.of(ctx).colorScheme.error,
                      fontSize: 12,
                    ),
                  ),
              ],
            ),
            actions: [
              TextButton(
                onPressed: testing ? null : () => Navigator.pop(ctx),
                child: const Text('Cancel'),
              ),
              TextButton.icon(
                onPressed: testing
                    ? null
                    : () async {
                        final activeUrl = _api.baseUrl;
                        setDialogState(() {
                          testing = true;
                          connectionMessage = null;
                        });
                        try {
                          _api.baseUrl = ApiService.normalizeBaseUrl(ctrl.text);
                          await _api.checkHealth();
                          if (!ctx.mounted) return;
                          setDialogState(() {
                            connectionOk = true;
                            connectionMessage = 'Backend is connected.';
                          });
                        } catch (error) {
                          if (!ctx.mounted) return;
                          setDialogState(() {
                            connectionOk = false;
                            connectionMessage = 'Connection failed: $error';
                          });
                        } finally {
                          _api.baseUrl = activeUrl;
                          if (ctx.mounted) {
                            setDialogState(() => testing = false);
                          }
                        }
                      },
                icon: testing
                    ? const SizedBox.square(
                        dimension: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.wifi_tethering, size: 18),
                label: Text(testing ? 'Testing' : 'Test'),
              ),
              FilledButton(
                onPressed: testing ? null : () => Navigator.pop(ctx, ctrl.text),
                child: const Text('Save'),
              ),
            ],
          ),
        );
      },
    );
    ctrl.dispose();
    if (result != null) {
      late final String normalized;
      try {
        normalized = ApiService.normalizeBaseUrl(result);
      } on FormatException catch (error) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Invalid backend URL: $error')),
        );
        return;
      }
      final prefs = await SharedPreferences.getInstance();
      if (!mounted) return;
      await prefs.setString('vibefit_server_url', normalized);
      setState(() => _api.baseUrl = normalized);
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
    late final int nOutfits;
    try {
      nOutfits = ApiService.requestedOutfitCount(query);
    } on FormatException catch (error) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(error.message)),
      );
      return;
    }
    final promptBudget = ApiService.requestedBudgetInr(query);
    final effectiveBudget = promptBudget ?? _budget.round();
    if (promptBudget != null && promptBudget >= 1000 && promptBudget <= 15000) {
      setState(() => _budget = promptBudget.toDouble());
    }
    setState(() => _loading = true);
    try {
      final resp = await _api.recommend(
        query: query,
        gender: _gender,
        budgetInr: effectiveBudget,
        preferredColor: _selectedColor,
        nOutfits: nOutfits,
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
          content: Text('Could not build a look: $e'),
          duration: const Duration(seconds: 5),
        ),
      );
    }
  }

  Widget _label(String text) => Padding(
        padding: const EdgeInsets.only(top: 20, bottom: 10),
        child: Text(text,
            style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
      );

  Widget _occasion((String, IconData, Color, String) vibe) {
    final selected = _queryCtrl.text == vibe.$4;
    return Material(
      color: selected ? const Color(0xFFF8E3EA) : Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side:
            BorderSide(color: selected ? _wine : Colors.transparent, width: 2),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: () => setState(() => _queryCtrl.text = vibe.$4),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            CircleAvatar(
              backgroundColor: vibe.$3,
              child: Icon(vibe.$2, color: Colors.white, size: 22),
            ),
            const SizedBox(height: 6),
            Text(vibe.$1,
                style:
                    const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
          ],
        ),
      ),
    );
  }

  Widget _colorDot(String name, Color color) {
    final selected = _selectedColor == name;
    return Tooltip(
      message: name,
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: () => setState(() => _selectedColor = selected ? null : name),
        child: Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            color: color,
            shape: BoxShape.circle,
            border: Border.all(
                color: selected ? _wine : const Color(0xFFD9CFC6),
                width: selected ? 4 : 1),
          ),
        ),
      ),
    );
  }

  Widget _header() => Container(
        width: double.infinity,
        padding: EdgeInsets.fromLTRB(
            20, MediaQuery.of(context).padding.top + 12, 12, 24),
        decoration: const BoxDecoration(
          color: _wine,
          borderRadius: BorderRadius.vertical(bottom: Radius.circular(32)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Expanded(
                  child: Text('VibeFit',
                      style: TextStyle(
                          color: _marigold, fontWeight: FontWeight.w800)),
                ),
                IconButton(
                  onPressed: _editServerUrl,
                  tooltip: 'Backend Server Settings',
                  color: Colors.white,
                  icon: const Icon(Icons.settings_outlined),
                ),
              ],
            ),
            const Text('Where are you\ngoing today?',
                style: TextStyle(
                    color: Colors.white,
                    fontSize: 30,
                    height: 1.15,
                    fontWeight: FontWeight.w800)),
          ],
        ),
      );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _cream,
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
          child: Center(
            heightFactor: 1,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: SizedBox(
                width: double.infinity,
                height: 54,
                child: FilledButton(
                  onPressed: _loading ? null : _generate,
                  style: FilledButton.styleFrom(backgroundColor: _wine),
                  child: Text(
                    _loading ? 'Styling outfits...' : 'Show my looks →',
                    style: const TextStyle(
                        fontSize: 16, fontWeight: FontWeight.w800),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: SingleChildScrollView(
            child: Column(
              children: [
                _header(),
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: double.infinity,
                        child: SegmentedButton<String>(
                          segments: const [
                            ButtonSegment(value: 'Women', label: Text('Women')),
                            ButtonSegment(value: 'Men', label: Text('Men')),
                          ],
                          selected: {_gender},
                          onSelectionChanged: (s) =>
                              setState(() => _gender = s.first),
                        ),
                      ),
                      const SizedBox(height: 14),
                      TextField(
                        controller: _queryCtrl,
                        maxLines: 2,
                        maxLength: 500,
                        onChanged: (_) => setState(() {}),
                        decoration: InputDecoration(
                          filled: true,
                          fillColor: Colors.white,
                          hintText: 'Describe your plan',
                          border: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(18)),
                        ),
                      ),
                      _label('Pick an occasion'),
                      GridView.count(
                        crossAxisCount: 4,
                        shrinkWrap: true,
                        padding: EdgeInsets.zero,
                        physics: const NeverScrollableScrollPhysics(),
                        mainAxisSpacing: 10,
                        crossAxisSpacing: 10,
                        childAspectRatio: 0.85,
                        children: _quickVibes.map(_occasion).toList(),
                      ),
                      _label('Budget: ₹${_budget.round()}'),
                      Slider(
                        value: _budget,
                        min: 1000,
                        max: 15000,
                        divisions: 28,
                        onChanged: (v) => setState(() => _budget = v),
                      ),
                      _label('Colour (optional)'),
                      Wrap(
                        spacing: 10,
                        runSpacing: 10,
                        children: _colors.entries
                            .map((e) => _colorDot(e.key, e.value))
                            .toList(),
                      ),
                    ],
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
