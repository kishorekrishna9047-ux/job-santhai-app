package com.jobsanthai.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.jobsanthai.dto.ChatMessageRequest;
import com.jobsanthai.dto.RegisterRequest;
import com.jobsanthai.service.GeminiService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class ChatControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private GeminiService geminiService;

    @Test
    void strictJsonValidationWorks() throws Exception {
        var dto = geminiService.parseAndValidateJson("""
                ```json
                {"role":"Java Developer","city":"Trichy","skills":"Java, Spring Boot","experience":"Fresher","shift":"Full Time","expected_salary":18000}
                ```
                """);
        assertEquals("Java Developer", dto.getRole());
        assertEquals("full-time", dto.getShift());
        assertEquals(18000, dto.getExpectedSalary());

        assertThrows(IllegalArgumentException.class, () ->
                geminiService.parseAndValidateJson("{\"expected_salary\": -500}"));
    }

    @Test
    void chatInterviewCompletesProfileStepByStep() throws Exception {
        RegisterRequest reg = new RegisterRequest();
        reg.setName("Priya");
        reg.setEmail("priya.chat@example.com");
        reg.setPassword("pass123");
        reg.setPreferredLanguage("en");

        MvcResult regRes = mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(reg)))
                .andExpect(status().isCreated())
                .andReturn();

        String token = objectMapper.readTree(regRes.getResponse().getContentAsString()).get("token").asText();

        MvcResult startRes = mockMvc.perform(post("/api/chat/start")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"language\":\"en\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.currentStep").value("ROLE"))
                .andExpect(jsonPath("$.profileComplete").value(false))
                .andReturn();

        long sessionId = objectMapper.readTree(startRes.getResponse().getContentAsString()).get("sessionId").asLong();

        String[] answers = {
                "Flutter Developer",
                "Trichy",
                "Flutter, Dart, REST API",
                "Fresher",
                "full-time",
                "15000"
        };

        JsonNode lastNode = null;
        for (String ans : answers) {
            ChatMessageRequest req = new ChatMessageRequest();
            req.setSessionId(sessionId);
            req.setMessage(ans);
            req.setLanguage("en");

            MvcResult msgRes = mockMvc.perform(post("/api/chat/message")
                            .header("Authorization", "Bearer " + token)
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(objectMapper.writeValueAsString(req)))
                    .andExpect(status().isOk())
                    .andReturn();
            lastNode = objectMapper.readTree(msgRes.getResponse().getContentAsString());
        }

        assertNotNull(lastNode);
        assertTrue(lastNode.get("profileComplete").asBoolean());
        assertEquals("COMPLETED", lastNode.get("currentStep").asText());
        assertEquals("Trichy", lastNode.get("profile").get("city").asText());
        assertEquals(15000, lastNode.get("profile").get("expectedSalary").asInt());

        ChatMessageRequest updateCity = new ChatMessageRequest();
        updateCity.setSessionId(sessionId);
        updateCity.setMessage("Actually, I prefer Chennai instead.");
        updateCity.setLanguage("en");

        MvcResult updateRes = mockMvc.perform(post("/api/chat/message")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(updateCity)))
                .andExpect(status().isOk())
                .andReturn();
        JsonNode updatedNode = objectMapper.readTree(updateRes.getResponse().getContentAsString());
        assertEquals("Chennai", updatedNode.get("profile").get("city").asText());
        assertEquals("Flutter Developer", updatedNode.get("profile").get("role").asText());
        assertTrue(updatedNode.get("profileComplete").asBoolean());
    }

    @Test
    void genericJobRequestAsksForRoleAndSupportsSkipAndTanglish() throws Exception {
        RegisterRequest reg = new RegisterRequest();
        reg.setName("Karthik");
        reg.setEmail("karthik.chat@example.com");
        reg.setPassword("pass123");
        reg.setPreferredLanguage("ta");

        MvcResult regRes = mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(reg)))
                .andExpect(status().isCreated())
                .andReturn();

        String token = objectMapper.readTree(regRes.getResponse().getContentAsString()).get("token").asText();

        MvcResult startRes = mockMvc.perform(post("/api/chat/start")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"language\":\"en\"}"))
                .andExpect(status().isOk())
                .andReturn();

        long sessionId = objectMapper.readTree(startRes.getResponse().getContentAsString()).get("sessionId").asLong();

        ChatMessageRequest genericReq = new ChatMessageRequest();
        genericReq.setSessionId(sessionId);
        genericReq.setMessage("I need a job");
        genericReq.setLanguage("en");
        MvcResult genericRes = mockMvc.perform(post("/api/chat/message")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(genericReq)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.currentStep").value("ROLE"))
                .andExpect(jsonPath("$.profileComplete").value(false))
                .andReturn();
        assertTrue(objectMapper.readTree(genericRes.getResponse().getContentAsString())
                .get("profile").get("role").isNull());

        String[] steps = {"Driver job", "திருச்சி", "skip", "Fresher", "முழு நேரம்", "skip"};
        JsonNode last = null;
        for (String ans : steps) {
            ChatMessageRequest req = new ChatMessageRequest();
            req.setSessionId(sessionId);
            req.setMessage(ans);
            req.setLanguage("ta");
            MvcResult res = mockMvc.perform(post("/api/chat/message")
                            .header("Authorization", "Bearer " + token)
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(objectMapper.writeValueAsString(req)))
                    .andExpect(status().isOk())
                    .andReturn();
            last = objectMapper.readTree(res.getResponse().getContentAsString());
        }

        assertNotNull(last);
        assertTrue(last.get("profileComplete").asBoolean());
        assertEquals("Driver", last.get("profile").get("role").asText());
        assertEquals("Trichy", last.get("profile").get("city").asText());
        assertEquals("full-time", last.get("profile").get("shift").asText());
        assertEquals("Any", last.get("profile").get("skills").asText());
        assertEquals(0, last.get("profile").get("expectedSalary").asInt());
    }
}
