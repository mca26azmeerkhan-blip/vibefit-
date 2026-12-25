import 'package:flutter/material.dart';
import 'screens/home_screen.dart';

void main() {
  runApp(const VibeFitApp());
}

class VibeFitApp extends StatelessWidget {
  const VibeFitApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'VibeFit AI',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorSchemeSeed: const Color(0xFF42275A),
      ),
      home: const HomeScreen(),
    );
  }
}
