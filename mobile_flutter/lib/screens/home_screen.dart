import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';
import '../models/vibefit_models.dart';
import '../services/api_service.dart';
import 'build_look_screen.dart';
import 'mood_board_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final TextEditingController _queryCtrl = TextEditingController(
    text: 'I need a polished outfit for a date night at a hotel',
  );
  final ApiService _api = ApiService();
  late Future<TrendFeed> _trendsFuture;

  String? _gender;
  double _budget = 4000;
  String? _selectedColor;
  String _accessoryMode = 'auto';
  String _buildAround = 'auto';
  String _flowMode = 'complete';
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
    _trendsFuture = _loadTrends();
  }

  Future<TrendFeed> _loadTrends() async {
    await _loadSavedServerUrl();
    return _api.loadTrends();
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
      setState(() {
        _api.baseUrl = normalized;
        _trendsFuture = _api.loadTrends();
      });
    }
  }

  String _displayTrendDate(String isoDate) {
    final parsed = DateTime.parse(isoDate);
    const months = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec',
    ];
    return '${parsed.day} ${months[parsed.month - 1]} ${parsed.year}';
  }

  Future<void> _openTrendStore(String store, String link) async {
    final opened = await launchUrl(
      Uri.parse(link),
      mode: LaunchMode.externalApplication,
    );
    if (!opened && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not open $store search.')),
      );
    }
  }

  Widget _trendingNow() => FutureBuilder<TrendFeed>(
        future: _trendsFuture,
        builder: (context, snapshot) {
          if (snapshot.hasError) {
            return Row(
              children: [
                const Expanded(
                  child: Text(
                    'Trending styles are unavailable right now.',
                    style: TextStyle(fontSize: 12, color: Colors.black54),
                  ),
                ),
                TextButton(
                  onPressed: () =>
                      setState(() => _trendsFuture = _api.loadTrends()),
                  child: const Text('Retry'),
                ),
              ],
            );
          }
          if (!snapshot.hasData) {
            return const Padding(
              padding: EdgeInsets.symmetric(vertical: 10),
              child: Text(
                'Loading trending styles…',
                style: TextStyle(fontSize: 11, color: Colors.black54),
              ),
            );
          }

          final feed = snapshot.data!;
          final visible =
              _gender == null ? feed.trends : feed.forGender(_gender!);
          if (visible.isEmpty) return const SizedBox.shrink();

          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  const Expanded(
                    child: Text(
                      'Trending now',
                      style:
                          TextStyle(fontSize: 19, fontWeight: FontWeight.w800),
                    ),
                  ),
                  Text(
                    'Updated ${_displayTrendDate(feed.lastUpdated)}',
                    style: const TextStyle(fontSize: 10, color: Colors.black54),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              const Text(
                'Curated style themes. Store results open separately.',
                style: TextStyle(fontSize: 11, color: Colors.black54),
              ),
              const SizedBox(height: 10),
              SizedBox(
                height: 250,
                child: ListView.separated(
                  scrollDirection: Axis.horizontal,
                  itemCount: visible.length,
                  separatorBuilder: (_, __) => const SizedBox(width: 10),
                  itemBuilder: (context, index) {
                    final trend = visible[index];
                    return Container(
                      width: 272,
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(18),
                        border: Border.all(color: const Color(0xFFEAE2D6)),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            trend.name,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                          const SizedBox(height: 7),
                          Text(
                            '${trend.gender == 'All' ? 'Men & Women' : trend.gender} • ${trend.occasion.replaceAll('_', ' ')} • added ${_displayTrendDate(trend.dateAdded)}',
                            style: const TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w700,
                              color: _wine,
                            ),
                          ),
                          const SizedBox(height: 7),
                          Expanded(
                            child: Text(
                              trend.searchWords.join(' · '),
                              maxLines: 3,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 11,
                                height: 1.3,
                                color: Colors.black54,
                              ),
                            ),
                          ),
                          TextButton.icon(
                            onPressed: () =>
                                _openTrendStore('source', trend.sourceUrl),
                            style: TextButton.styleFrom(
                              padding:
                                  const EdgeInsets.symmetric(horizontal: 2),
                              minimumSize: const Size(0, 26),
                              tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                            ),
                            icon: const Icon(Icons.open_in_new, size: 11),
                            label: SizedBox(
                              width: 180,
                              child: Text(
                                trend.sourceName,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(fontSize: 9),
                              ),
                            ),
                          ),
                          Wrap(
                            spacing: 4,
                            runSpacing: 2,
                            children: trend.storeLinks.entries.map((entry) {
                              return TextButton(
                                onPressed: () =>
                                    _openTrendStore(entry.key, entry.value),
                                style: TextButton.styleFrom(
                                  padding:
                                      const EdgeInsets.symmetric(horizontal: 7),
                                  minimumSize: const Size(0, 30),
                                  tapTargetSize:
                                      MaterialTapTargetSize.shrinkWrap,
                                ),
                                child: Text(entry.key,
                                    style: const TextStyle(fontSize: 10)),
                              );
                            }).toList(),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
            ],
          );
        },
      );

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
      var gender = _gender;
      if (gender == null) {
        final parsed = await _api.parseBuildLook(
          query: query,
          budgetInr: effectiveBudget,
          preferredColor: _selectedColor,
        );
        gender = parsed.intent.gender;
        if (gender == null) {
          if (!mounted) return;
          setState(() => _loading = false);
          gender = await _askGender();
          if (gender == null) return;
        }
        setState(() => _gender = gender);
      }
      final resp = await _api.recommend(
        query: query,
        gender: gender,
        budgetInr: effectiveBudget,
        preferredColor: _selectedColor,
        nOutfits: nOutfits,
        accessoryMode: _accessoryMode,
        buildAround: _buildAround,
      );
      if (!mounted) return;
      setState(() => _loading = false);
      if (resp.outfits.isEmpty) {
        await showDialog<void>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text('No exact match yet'),
            content: Text(resp.clarificationQuestion ??
                'No products match these filters. Edit the request, occasion or budget and try again.'),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: const Text('Edit request'),
              ),
            ],
          ),
        );
        return;
      }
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

  Future<String?> _askGender() => showDialog<String>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Who are you shopping for?'),
          content:
              const Text('The clothing item alone does not determine gender.'),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: const Text('Cancel')),
            FilledButton(
                onPressed: () => Navigator.pop(dialogContext, 'Men'),
                child: const Text('Men')),
            FilledButton(
                onPressed: () => Navigator.pop(dialogContext, 'Women'),
                child: const Text('Women')),
          ],
        ),
      );

  Future<void> _startBuildFlow() async {
    final query = _queryCtrl.text.trim();
    if (query.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Type the item you want to start with.')),
      );
      return;
    }
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => BuildLookScreen(
          api: _api,
          initialQuery: query,
          selectedGender: _gender,
          budgetInr: ApiService.requestedBudgetInr(query) ?? _budget.round(),
          preferredColor: _selectedColor,
        ),
      ),
    );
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
                  onPressed: _loading
                      ? null
                      : (_flowMode == 'build' ? _startBuildFlow : _generate),
                  style: FilledButton.styleFrom(backgroundColor: _wine),
                  child: Text(
                    _loading
                        ? 'Styling outfits...'
                        : (_flowMode == 'build'
                            ? 'Choose my item →'
                            : 'Show my looks →'),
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
                          emptySelectionAllowed: true,
                          segments: const [
                            ButtonSegment(value: 'Women', label: Text('Women')),
                            ButtonSegment(value: 'Men', label: Text('Men')),
                          ],
                          selected: _gender == null ? <String>{} : {_gender!},
                          onSelectionChanged: (s) => setState(
                              () => _gender = s.isEmpty ? null : s.first),
                        ),
                      ),
                      const Padding(
                        padding: EdgeInsets.only(top: 4),
                        child: Text(
                          'Shopping for (optional; VibeFit asks only if the request does not say)',
                          style: TextStyle(fontSize: 11, color: Colors.black54),
                        ),
                      ),
                      const SizedBox(height: 12),
                      SegmentedButton<String>(
                        segments: const [
                          ButtonSegment(
                              value: 'build', label: Text('Build My Look')),
                          ButtonSegment(
                              value: 'complete', label: Text('Complete looks')),
                        ],
                        selected: {_flowMode},
                        onSelectionChanged: (selection) =>
                            setState(() => _flowMode = selection.first),
                      ),
                      const SizedBox(height: 14),
                      _trendingNow(),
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
                      SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        child: Row(
                          children: _quickVibes
                              .map((vibe) => Padding(
                                    padding: const EdgeInsets.only(right: 8),
                                    child: SizedBox(
                                        width: 84,
                                        height: 88,
                                        child: _occasion(vibe)),
                                  ))
                              .toList(),
                        ),
                      ),
                      _label('Budget: ₹${_budget.round()}'),
                      Slider(
                        value: _budget,
                        min: 1000,
                        max: 15000,
                        divisions: 28,
                        onChanged: (v) => setState(() => _budget = v),
                      ),
                      if (_flowMode == 'complete') ...[
                        _label('Accessories'),
                        SegmentedButton<String>(
                          segments: const [
                            ButtonSegment(
                              value: 'auto',
                              label: Text('Auto · 0–2'),
                              icon: Icon(Icons.auto_awesome_outlined),
                            ),
                            ButtonSegment(
                              value: 'include',
                              label: Text('Include · up to 2'),
                              icon: Icon(Icons.add_circle_outline),
                            ),
                          ],
                          selected: {_accessoryMode},
                          onSelectionChanged: (selection) =>
                              setState(() => _accessoryMode = selection.first),
                        ),
                        const SizedBox(height: 4),
                        const Text(
                          'Only suitable current items are added. Their prices count toward your budget; temple and funeral looks stay accessory-free.',
                          style: TextStyle(fontSize: 11, color: Colors.black54),
                        ),
                        _label('Start with'),
                        DropdownButtonFormField<String>(
                          isExpanded: true,
                          initialValue: _buildAround,
                          decoration: const InputDecoration(
                            filled: true,
                            fillColor: Colors.white,
                            border: OutlineInputBorder(),
                          ),
                          items: const [
                            DropdownMenuItem(
                                value: 'auto',
                                child: Text('Auto — complete outfit')),
                            DropdownMenuItem(
                                value: 'top', child: Text('Top / shirt')),
                            DropdownMenuItem(
                                value: 'bottom',
                                child: Text('Jeans / skirt / trousers')),
                            DropdownMenuItem(
                                value: 'footwear',
                                child: Text('Shoes / footwear')),
                            DropdownMenuItem(
                                value: 'onepiece',
                                child: Text('Dress / one-piece')),
                            DropdownMenuItem(
                                value: 'outerwear',
                                child: Text('Jacket / outerwear')),
                          ],
                          onChanged: (value) {
                            if (value != null) {
                              setState(() => _buildAround = value);
                            }
                          },
                        ),
                        const SizedBox(height: 4),
                        const Text(
                          'Choose the first item. VibeFit matches the other clothes, shoes and suitable accessories around it.',
                          style: TextStyle(fontSize: 11, color: Colors.black54),
                        ),
                      ],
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
