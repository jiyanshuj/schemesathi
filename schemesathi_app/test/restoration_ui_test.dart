import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_application_1/citizen_form/form.dart';
import 'package:flutter_application_1/citizen_form/form_service.dart';
import 'package:flutter_application_1/home/categories_directory_page.dart';
import 'package:flutter_application_1/home/home_page.dart';
import 'package:flutter_application_1/schemes/guidance.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body) => http.Response.bytes(
  utf8.encode(jsonEncode(body)),
  200,
  headers: {'content-type': 'application/json; charset=utf-8'},
);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    await FormService.clearSession();
  });

  testWidgets(
    'category directory restores sector metadata and passes exact API query',
    (tester) async {
      String? selectedQuery;
      await http.runWithClient(
        () async {
          await tester.pumpWidget(
            MaterialApp(
              home: CategoriesDirectoryPage(
                onSelectCategory: (q) => selectedQuery = q,
              ),
            ),
          );
          await tester.pumpAndSettle();
          expect(
            find.text('Agriculture, Rural & Environment'),
            findsOneWidget,
          );
          expect(
            find.text('Social Welfare & Empowerment'),
            findsOneWidget,
          );
          expect(find.byIcon(Icons.eco_outlined), findsOneWidget);
          expect(
            find.textContaining('irrigation, livestock'),
            findsOneWidget,
          );

          await tester.tap(find.text('Agriculture, Rural & Environment'));
          await tester.pumpAndSettle();
          expect(selectedQuery, 'Agriculture,Rural & Environment');
        },
        () => MockClient((request) async {
          if (request.url.path == '/schemes/categories') {
            return _json({
              'categories': [
                'Agriculture,Rural & Environment',
                'Social welfare & Empowerment',
              ],
            });
          }
          return _json({});
        }),
      );
    },
  );

  testWidgets(
    'citizen form step 5 restores styled checklist and hides untouched null/false fields',
    (tester) async {
      await http.runWithClient(
        () async {
          await tester.pumpWidget(
            const MaterialApp(home: CitizenProfileSetupPage()),
          );
          await tester.pumpAndSettle();
          for (int i = 0; i < 4; i++) {
            await tester.tap(find.text('Proceed to Next Step'));
            await tester.pumpAndSettle();
          }
          expect(find.text('Available Documents & Records'), findsOneWidget);
          expect(find.text('Selected Documents: 0'), findsOneWidget);
          expect(find.text('Aadhaar Card'), findsOneWidget);
          expect(find.text('local residence outside'), findsNothing);
          expect(find.text('household size'), findsNothing);
          expect(find.text('null'), findsNothing);
          expect(find.text('false'), findsNothing);

          await tester.tap(find.text('Select All'));
          await tester.pumpAndSettle();
          expect(find.text('Selected Documents: 1'), findsOneWidget);
        },
        () => MockClient((request) async {
          if (request.url.path == '/documents/preview') {
            return _json({
              'documents': ['Aadhaar Card'],
            });
          }
          return _json({});
        }),
      );
    },
  );

  testWidgets(
    'home dashboard restores pastel category tiles and Documents bottom nav label',
    (tester) async {
      await http.runWithClient(
        () async {
          await tester.pumpWidget(
            const MaterialApp(home: SchemeSathiHomePage(userName: 'Citizen')),
          );
          await tester.pumpAndSettle();
          expect(find.text('Agriculture\n& Farmers'), findsOneWidget);
          expect(find.text('Students &\nEducation'), findsOneWidget);
          expect(find.byIcon(Icons.eco_rounded), findsOneWidget);
          expect(find.text('Documents'), findsOneWidget);
          expect(find.text('My documents'), findsNothing);
        },
        () => MockClient((request) async {
          return switch (request.url.path) {
            '/schemes/categories' => _json({
              'categories': [
                'Agriculture,Rural & Environment',
                'Education & Learning',
              ],
            }),
            '/schemes/latest' => _json({'schemes': []}),
            '/eligibility/recommendations' => _json({
              'eligible': [],
              'needs_more_information': [],
              'application_closed': [],
              'ineligible': [],
            }),
            '/upcoming-milestones' => _json({'milestones': []}),
            '/notifications' => _json({
              'notifications': [],
              'unread_count': 0,
            }),
            _ => _json({}),
          };
        }),
      );
    },
  );

  testWidgets(
    'openGuide opens styled modal bottom sheet for scheme details',
    (tester) async {
      await http.runWithClient(
        () async {
          await tester.pumpWidget(
            MaterialApp(
              home: Scaffold(
                body: Builder(
                  builder: (context) => ElevatedButton(
                    onPressed: () => openGuide(context, 'check', key: 'apy'),
                    child: const Text('Open'),
                  ),
                ),
              ),
            ),
          );
          await tester.tap(find.text('Open'));
          await tester.pumpAndSettle();
          expect(find.byType(DraggableScrollableSheet), findsOneWidget);
          expect(find.text('Atal Pension Yojana'), findsOneWidget);
          expect(find.text('Save scheme'), findsOneWidget);
          await tester.scrollUntilVisible(
            find.text('Ask about these sources'),
            300,
            scrollable: find.byType(Scrollable).last,
          );
          expect(find.text('Ask about these sources'), findsOneWidget);
        },
        () => MockClient((request) async {
          return switch (request.url.path) {
            '/profile' => _json({}),
            '/schemes/apy' => _json({
              'scheme_key': 'apy',
              'name': 'Atal Pension Yojana',
              'state': 'Central',
              'authority': 'DFS',
              'application_status': 'open',
              'apply_links': ['https://npscra.nsdl.co.in'],
              'data': {
                'title': 'Atal Pension Yojana',
                'level': 'Central',
                'description': 'Contributory pension.',
                'benefits': 'Fixed pension ₹1,000 to ₹5,000.',
              },
            }),
            '/eligibility/check' => _json({
              'scheme_title': 'Atal Pension Yojana',
              'status': 'eligible',
              'is_application_open': true,
              'citations': [
                {
                  'title': 'APY FAQ',
                  'section': 'Eligibility',
                  'url': 'https://financialservices.gov.in/apy',
                  'quote': 'Age 18-39',
                  'authority': 'DFS',
                  'reference': 'DFS',
                  'retrieved_at': '2026-12-17T00:00:00Z',
                },
              ],
              'criteria': [],
              'passed_conditions': ['Entry age 18–39'],
              'failed_conditions': [],
              'checklist': [],
              'missing_information': [],
            }),
            _ => _json({}),
          };
        }),
      );
    },
  );
}
