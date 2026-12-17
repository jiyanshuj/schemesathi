import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_application_1/citizen_form/form_service.dart';
import 'package:flutter_application_1/schemes/guidance.dart';
import 'package:flutter_application_1/schemes/scheme_model.dart';
import 'package:flutter_application_1/schemes/schemes_page.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, dynamic> listing(String key, {String summary = ''}) => {
  'verification_scope': 'official_listing',
  'scheme_key': key,
  'name': 'Listing $key',
  'source_url': 'https://example.gov.in/$key',
  'authority': 'Test department',
  'verified_at': '2026-01-15T00:00:00Z',
  'source_quote': 'Listing text in government directory',
  'source_page': 3,
  'application_status': null,
  'deadline': null,
  'data': {
    'title': 'Listing $key',
    'description': summary,
    'categories': ['Education'],
    'level': 'Central',
  },
};

http.Response jsonResponse(Object body) => http.Response(jsonEncode(body), 200);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    await FormService.clearSession();
  });

  test('official listing never implies a match or an open application', () {
    final item = SchemeItem.fromJson({
      ...listing('test'),
      'status': 'eligible',
      'match_percentage': 100,
      'application_status': 'open',
      'is_application_open': true,
      'apply_link': 'https://example.gov.in/form',
    });
    expect(item.isOfficialListing, isTrue);
    expect(item.matchBadge, 'Official listing');
    expect(item.isEligible, isFalse);
    expect(item.matchPercentage, 0);
    expect(item.isApplicationOpen, isFalse);
    expect(item.applicationStatus, 'unknown');
    expect(item.applyLink, isNull);
    expect(item.officialLink, 'https://example.gov.in/test');
    expect(item.summary, contains('official source'));
  });

  testWidgets(
    'listing shows the source and bookmark without a profile verdict',
    (tester) async {
      final calls = <String>[];
      await http.runWithClient(
        () async {
          await tester.pumpWidget(
            const MaterialApp(
              home: Guide(section: 'check', schemeKey: 'test'),
            ),
          );
          await tester.pumpAndSettle();
          expect(calls, ['/profile', '/schemes/test']);
          expect(find.text('Listing test'), findsOneWidget);
          expect(find.text('Official listing'), findsOneWidget);
          expect(find.text('Summary from source'), findsOneWidget);
          expect(find.text('Listing checked on 2026-01-15'), findsOneWidget);
          expect(find.text('PDF page 3'), findsOneWidget);
          expect(find.text('Save scheme'), findsOneWidget);
          expect(find.text('View official source'), findsOneWidget);
          expect(find.textContaining('have not been reviewed'), findsOneWidget);
          expect(find.textContaining('Likely eligible'), findsNothing);
          expect(find.text('Ask about these sources'), findsNothing);
          expect(find.text('Official portal'), findsNothing);
        },
        () => MockClient((request) async {
          calls.add(request.url.path);
          return jsonResponse(
            request.url.path == '/schemes/test'
                ? listing('test', summary: 'Summary from source')
                : {},
          );
        }),
      );
    },
  );

  testWidgets(
    'page responses and debounced searches cannot overwrite a new search',
    (tester) async {
      final secondPage = Completer<http.Response>();
      final pages = <Uri>[];
      await http.runWithClient(
        () async {
          await tester.pumpWidget(
            const MaterialApp(
              home: SchemeSathiSchemesPage(initialFilterIndex: 2),
            ),
          );
          await tester.pumpAndSettle();
          expect(find.text('Listing first'), findsOneWidget);
          expect(find.text('Official listing'), findsOneWidget);
          expect(find.text('Ask AI'), findsNothing);
          final load = find.textContaining('Load More Schemes');
          await tester.ensureVisible(load);
          await tester.tap(load);
          await tester.pump();
          expect(pages.last.queryParameters['skip'], '1');
          final search = find.byType(TextField);
          await tester.enterText(search, 'new');
          await tester.pump(const Duration(milliseconds: 400));
          await tester.pumpAndSettle();
          secondPage.complete(
            jsonResponse({
              'schemes': [listing('stale')],
            }),
          );
          await tester.pumpAndSettle();
          expect(find.text('Listing new'), findsOneWidget);
          expect(find.text('1 published scheme'), findsOneWidget);
          expect(find.text('Listing stale'), findsNothing);
          expect(load, findsNothing);
          await tester.enterText(search, 'pending');
          await tester.enterText(search, 'new');
          await tester.pump(const Duration(milliseconds: 400));
          await tester.pumpAndSettle();
          expect(
            pages.every((u) => u.queryParameters['level'] == 'Central'),
            isTrue,
          );
          expect(
            pages.any((u) => u.queryParameters['q'] == 'pending'),
            isFalse,
          );
          expect(find.text('Listing new'), findsOneWidget);
        },
        () => MockClient((request) async {
          final url = request.url;
          final query = url.queryParameters['q'];
          if (url.path == '/schemes/count') {
            return jsonResponse({'count': query == null ? 2 : 1});
          }
          if (url.path == '/schemes') {
            pages.add(url);
            if (url.queryParameters['skip'] == '1') return secondPage.future;
            return jsonResponse({
              'schemes': [listing(query ?? 'first')],
            });
          }
          return jsonResponse({'categories': [], 'states': []});
        }),
      );
    },
  );

  testWidgets('a full final page renders lazily and has no extra page', (
    tester,
  ) async {
    final count = Completer<http.Response>();
    await http.runWithClient(
      () async {
        await tester.pumpWidget(
          const MaterialApp(home: SchemeSathiSchemesPage()),
        );
        await tester.pumpAndSettle();
        expect(find.text('Example 0'), findsOneWidget);
        expect(find.text('Example 99'), findsNothing);
        expect(find.text('100 published schemes'), findsNothing);
        count.complete(jsonResponse({'count': 100}));
        await tester.pumpAndSettle();
        expect(find.text('100 published schemes'), findsOneWidget);
        await tester.scrollUntilVisible(
          find.text('Example 99'),
          1000,
          scrollable: find.byType(Scrollable).first,
        );
        await tester.pumpAndSettle();
        expect(find.text('Example 99'), findsOneWidget);
        expect(find.textContaining('Load More Schemes'), findsNothing);
      },
      () => MockClient((request) async {
        if (request.url.path == '/schemes/count') return count.future;
        if (request.url.path == '/schemes') {
          return jsonResponse({
            'schemes': List.generate(
              100,
              (i) => {
                'scheme_key': 'entry-$i',
                'name': 'Example $i',
                'verification_scope': 'official_listing',
              },
            ),
          });
        }
        return jsonResponse({'categories': [], 'states': []});
      }),
    );
  });
}
