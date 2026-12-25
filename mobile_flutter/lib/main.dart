import 'package:flutter/material.dart';
import 'screens/welcome_screen.dart';

void main() {
  runApp(const VibeFitApp());
}

class VibeFitApp extends StatelessWidget {
  const VibeFitApp({super.key});

  static const _wine = Color(0xFF6D2045);
  static const _marigold = Color(0xFFF2A93B);
  static const _cream = Color(0xFFFAF7F2);

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'VibeFit AI',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: _wine,
          brightness: Brightness.light,
        ).copyWith(
          primary: _wine,
          secondary: _marigold,
          surface: _cream,
        ),
        scaffoldBackgroundColor: _cream,
        appBarTheme: const AppBarTheme(
          backgroundColor: _cream,
          foregroundColor: _wine,
          elevation: 0,
          centerTitle: false,
        ),
      ),
      home: const AppEntryScreen(),
    );
  }
}
